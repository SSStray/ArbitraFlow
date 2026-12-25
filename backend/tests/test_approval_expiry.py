from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.db.models import ActionRecord, HumanReview
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import utcnow
from app.workflows.state_machine import Conflict
from app.workflows.stream_ledger import replay


def expire_time(service, cid):
    with service.write(cid) as (db, _):
        review = db.scalar(
            select(HumanReview).filter_by(case_id=cid).order_by(HumanReview.id.desc())
        )
        review.expires_at = utcnow() - timedelta(seconds=1)


def test_expiry_at_exact_deadline(service, cid, approved, monkeypatch):
    deadline = utcnow()
    with service.write(cid) as (db, _):
        db.get(HumanReview, approved["review_id"]).expires_at = deadline
    monkeypatch.setattr("app.workflows.service.utcnow", lambda: deadline)
    monkeypatch.setattr("app.workflows.executor.utcnow", lambda: deadline)
    with pytest.raises(Conflict, match="approval expired"):
        service.execute(cid, "pay", approved)
    service.freeze_expired()
    assert service.detail(cid)["status"] == "VERIFIED"


def test_sweep_reopens_only_latest_approval_and_preserves_history(
    service, cid, pending
):
    modified = service.review(
        cid, "modify", dict(pending, decision="MODIFY_AND_APPROVE", amount=55)
    )
    expire_time(service, cid)
    history = service.detail(cid)["reviews"]
    service.freeze_expired()
    service.freeze_expired()
    reopened = service.detail(cid)
    assert (reopened["state"], reopened["status"]) == ("HUMAN_REVIEW", "VERIFIED")
    assert reopened["reviews"] == history
    assert reopened["fencing_token"] == modified["fencing_token"] + 1
    assert reopened["draft_hash"] == modified["draft_hash"] != pending["draft_hash"]
    events = [
        e
        for e in replay(service.sessions, cid, A.ADMIN_AUDIT)
        if e.payload.get("reason") == "approval_expired"
    ]
    assert len(events) == 1 and events[0].type == "HUMAN_INTERRUPT"
    assert events[0].audience_scope == A.ADMIN_AUDIT
    assert events[0].payload["fencing_token"] == reopened["fencing_token"]
    assert events[0].payload["review_id"] == modified["review_id"]
    with pytest.raises(Conflict):
        service.execute(cid, "stale", modified)

    request = dict(
        pending,
        draft_hash=reopened["draft_hash"],
        fencing_token=reopened["fencing_token"],
    )
    with pytest.raises(Conflict, match="draft hash"):
        service.review(
            cid, "wrong-draft", dict(request, draft_hash=pending["draft_hash"])
        )
    with pytest.raises(Conflict, match="stale fencing token"):
        service.review(
            cid, "stale", dict(request, fencing_token=modified["fencing_token"])
        )
    with patch.object(service.judgment, "invoke") as resume:
        renewed = service.review(cid, "renew", request)
        resume.assert_not_called()
    assert renewed["review_id"] != modified["review_id"]
    assert renewed["fencing_token"] == reopened["fencing_token"] + 1
    assert service.review(cid, "renew", request) == renewed
    with pytest.raises(Conflict, match="idempotency"):
        service.review(cid, "renew", dict(request, decision="REJECT"))
    service.freeze_expired()
    assert service.detail(cid)["status"] == "APPROVED"
    assert service.detail(cid)["reviews"][:-1] == history
    with pytest.raises(Conflict):
        service.execute(cid, "old", modified)
    assert service.execute(cid, "pay", renewed)["receipt"]["amount"] == 55


def test_review_auto_expires_with_exact_binding(service, cid, pending, approved):
    expire_time(service, cid)
    request = dict(
        pending,
        decision="MODIFY_AND_APPROVE",
        amount=12.34,
        fencing_token=approved["fencing_token"],
    )
    with pytest.raises(Conflict, match="idempotency"):
        service.review(cid, "approve", request)
    with pytest.raises(Conflict, match="stale fencing token"):
        service.review(cid, "old-version", pending)
    with pytest.raises(Conflict, match="stale fencing token"):
        service.review(cid, "missing-version", dict(request, fencing_token=None))
    with pytest.raises(Conflict, match="draft hash"):
        service.review(cid, "bad", dict(request, draft_hash="0" * 64))
    assert service.detail(cid)["fencing_token"] == approved["fencing_token"]

    renewed = service.review(cid, "new", request)
    assert renewed["fencing_token"] == approved["fencing_token"] + 2
    assert renewed["draft_hash"] != approved["draft_hash"]
    assert service.review(cid, "new", request) == renewed
    assert len(service.detail(cid)["reviews"]) == 2
    expiry, committed = replay(service.sessions, cid, A.ADMIN_AUDIT)[-2:]
    assert expiry.payload["reason"] == "approval_expired"
    assert expiry.payload["fencing_token"] + 1 == committed.payload["fencing_token"]
    assert committed.payload == renewed

    expire_time(service, cid)
    rejected = service.review(
        cid,
        "reject",
        {
            "decision": "REJECT",
            "draft_hash": renewed["draft_hash"],
            "fencing_token": renewed["fencing_token"],
        },
    )
    assert rejected["decision"] == service.detail(cid)["status"] == "REJECT"
    assert service.detail(cid)["state"] == "REJECTED"


def test_missing_interrupt_cannot_bypass_first_review(
    service, cid, pending, monkeypatch
):
    checkpoint = SimpleNamespace(
        interrupts=(), values={"decision": {"decision": "REJECT"}}
    )
    monkeypatch.setattr(service.judgment, "get_state", lambda _: checkpoint)
    with pytest.raises(Conflict, match="checkpoint decision mismatch"):
        service.review(cid, "approve", pending)
    assert not service.detail(cid)["reviews"]


def test_unreversed_action_prevents_renewal_and_duplicate_settlement(
    service, cid, approved
):
    with service.write(cid) as (db, _):
        db.add(
            ActionRecord(
                case_id=cid,
                kind="SETTLE",
                review_id=approved["review_id"],
                draft_hash=approved["draft_hash"],
                amount=0,
                receipt={},
            )
        )
    with patch.object(service.executor.adapter, "submit") as submit:
        with pytest.raises(Conflict, match="already settled"):
            service.execute(cid, "again", approved)
        submit.assert_not_called()
    expire_time(service, cid)
    with pytest.raises(Conflict, match="unreversed"):
        service.expire_approval(cid)
    with pytest.raises(Conflict, match="unreversed"):
        service.review(cid, "again", dict(approved, decision="APPROVE"))
    service.freeze_expired()
    assert service.detail(cid)["status"] == "APPROVED"
    assert service.detail(cid)["fencing_token"] == approved["fencing_token"]
