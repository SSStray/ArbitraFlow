from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import AdjudicationArtifact, FrozenDossier, HumanReview
from app.rl.critic_bandit import LinUCBCriticRouter, ope, paired_value, pareto
from app.schemas.domain import OrderSnapshot, PartyRole, utcnow
from app.workflows.state_machine import Conflict, digest


@pytest.mark.parametrize("mode", ["expired", "hash", "token", "tamper", "over_limit"])
def test_guards(service, cid, approved, mode):
    with service.write(cid) as (db, c):
        if mode == "expired":
            db.scalar(select(HumanReview)).expires_at = utcnow() - timedelta(minutes=1)
        if mode == "hash":
            approved["draft_hash"] = "f" * 64
        if mode == "token":
            approved["fencing_token"] -= 1
        if mode == "tamper":
            a = db.scalar(
                select(AdjudicationArtifact).order_by(AdjudicationArtifact.id.desc())
            )
            a.payload = dict(a.payload, recommended_refund_amount=999999)
        if mode == "over_limit":
            c.snapshot = dict(c.snapshot, order_amount=0)
    with pytest.raises(Conflict):
        service.execute(cid, "pay", approved)
    assert not service.detail(cid)["actions"]


@pytest.mark.parametrize("amount", [3000, 399.01])
def test_modified_ceiling(service, cid, pending, amount):
    with pytest.raises(Conflict):
        service.review(
            cid, "invalid", dict(pending, decision="MODIFY_AND_APPROVE", amount=amount)
        )


@pytest.mark.parametrize("requested,paid", [(0.30, 1), (1, 0.30)])
def test_prior_refunds_reduce_ceiling_in_whole_cents(service, requested, paid):
    order = OrderSnapshot(
        title="item",
        issue="damage",
        requested_amount=requested,
        order_amount=paid,
        refunded_amount=0.10,
    )
    cid = service.create(order)["id"]
    service.turn(cid, PartyRole.BUYER, "damaged", "buyer")
    service.turn(cid, PartyRole.MERCHANT, "confirmed", "merchant")
    service.freeze(cid)
    case = service.adjudicate(cid)
    request = {
        "decision": "MODIFY_AND_APPROVE",
        "draft_hash": case["draft_hash"],
        "fencing_token": case["fencing_token"],
        "amount": 0.21,
    }
    with pytest.raises(Conflict, match="invalid modified amount"):
        service.review(cid, "excess", request)
    approved = service.review(cid, "ok", dict(request, amount=0.20))
    assert service.execute(cid, "pay", approved)["receipt"]["amount"] == 0.20


def test_executor_rechecks_requested_limit(service, cid, approved, frozen, monkeypatch):
    from app.workflows import executor

    original = executor.bound_draft

    def over_request(*args):
        draft, dossier = original(*args)
        draft.recommended_refund_amount = 400
        return draft, dossier

    assert frozen.order.requested_amount < 400 < frozen.order.order_amount
    monkeypatch.setattr(executor, "bound_draft", over_request)
    with pytest.raises(Conflict, match="refund limit"):
        service.execute(cid, "over-request", approved)
    assert not service.detail(cid)["actions"]


def test_legacy_frozen_order_defaults_to_no_prior_refund(service, cid, frozen):
    with service.write(cid) as (db, case):
        order = frozen.order.model_dump(mode="json", exclude={"refunded_amount"})
        case.snapshot = order
        dossier = db.scalar(select(FrozenDossier).filter_by(case_id=cid))
        dossier.payload = dict(dossier.payload, order=order)
        dossier.content_hash = digest(dossier.payload)
    pending = service.adjudicate(cid)
    review = service.review(
        cid,
        "legacy",
        {
            "draft_hash": pending["draft_hash"],
            "fencing_token": pending["fencing_token"],
            "decision": "MODIFY_AND_APPROVE",
            "amount": order["requested_amount"],
        },
    )
    assert service.execute(cid, "pay", review)["receipt"]["amount"] == 399


def test_concurrent_and_compensate(service, cid, approved):
    with ThreadPoolExecutor(6) as pool:
        results = list(
            pool.map(lambda _: service.execute(cid, "same", approved), range(10))
        )
    assert (
        len({r["action_id"] for r in results})
        == len(service.detail(cid)["actions"])
        == 1
    )
    with pytest.raises(Conflict):
        service.execute(cid, "same", dict(approved, review_id=0))
    with pytest.raises(Conflict):
        service.execute(cid, "different", approved)
    request = {k: results[0][k] for k in ("action_id", "fencing_token")}
    assert service.execute(cid, "reverse", request, True) == service.execute(
        cid, "reverse", request, True
    )
    assert service.detail(cid)["status"] == "COMPENSATED"


def test_bandit_ope():
    x = [1.0] + [0.0] * 7
    logged = [
        {"features": x, "action": a, "quality": q, "cost": c, "propensity": 0.5}
        for a, q, c in [("CRITIC", 1, 1), ("DIRECT", 0.4, 0)]
    ]
    policy = LinUCBCriticRouter(alpha=0).fit(logged, 0.2)
    assert policy.choose(x) == "CRITIC"
    assert ope(logged, policy.choose, lambda x, a: 0.5, 0.2) == pytest.approx(
        {"ips": 0.8, "dr": 0.8}
    )
    assert ope(logged[:1], policy.choose, lambda x, a: 0.5, 0.2) == pytest.approx(
        {"ips": 1.6, "dr": 1.1}
    )
    paired = paired_value([{r["action"]: r for r in logged}], policy.choose, 0.2)
    assert paired["utility"] == pytest.approx(0.8)
    policy.update(x, "DIRECT", 2.0)
    assert policy.choose(x) == "DIRECT"
    assert pareto(logged + [{"quality": 0.2, "cost": 0.8}]) == logged
    with pytest.raises(ValueError):
        ope([dict(logged[0], propensity=0)], policy.choose, lambda *_: 0)


def test_review_cannot_be_superseded(service, cid, pending, approved):
    assert service.review(cid, "approve", pending)["review_id"] == approved["review_id"]
    with pytest.raises(Conflict):
        service.review(cid, "different", pending)
    with pytest.raises(Conflict):
        service.review(cid, "approve", dict(pending, decision="REJECT"))


def test_execute_without_approval(service, cid, pending):
    with pytest.raises(Conflict):
        service.execute(cid, "premature", dict(pending, review_id=1))


def test_approval_adapter_retry_reuses_external_id(service, cid, approved):
    seen = []

    def submit(op, kind, amount):
        seen.append(op)
        if len(seen) == 1:
            raise TimeoutError
        return {"external_id": op}

    service.executor.adapter.submit = submit
    with pytest.raises(TimeoutError):
        service.execute(cid, "execute", approved)
    assert service.detail(cid)["state"] == "HUMAN_REVIEW"
    result = service.execute(cid, "execute", approved)
    assert seen[0] == seen[1] == result["receipt"]["external_id"]
