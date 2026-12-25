from datetime import timedelta

import pytest

from app.harness.model_gateway import offline_response
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import OrderSnapshot, PartyRole, utcnow
from app.workflows.checkpointer import thread
from app.workflows.service import DisputeOrchestrationService
from app.workflows.state_machine import Conflict, digest
from app.workflows.stream_ledger import replay


def test_barrier_and_dossier(service, cid, frozen):
    assert set(frozen.branches) == {"logistics", "artifacts", "policy"}
    assert (
        len(frozen.matrix.conflicts) == 3 and len(frozen.authorized_evidence_ids) == 2
    )
    assert (
        digest(frozen.model_dump(mode="json"))
        == service.detail(cid)["dossier"]["content_hash"]
    )
    with pytest.raises(Conflict):
        service.upload(cid, PartyRole.BUYER, "other", text="late")


def test_disk_restart(settings):
    s = DisputeOrchestrationService(settings)
    cid = s.seed_demo()["id"]
    s.freeze(cid)
    c = s.adjudicate(cid)
    tid = c["id"] + "-" + str(c["fencing_token"] - 1)
    assert s.judgment.get_state(thread(tid)).interrupts
    s.close()
    s = DisputeOrchestrationService(settings)
    try:
        config = thread(tid)
        assert s.judgment.get_state(config).interrupts
        s.review(
            cid,
            "accept",
            {
                "draft_hash": c["draft_hash"],
                "fencing_token": c["fencing_token"],
                "decision": "APPROVE",
            },
        )
        assert s.judgment.get_state(config).values["decision"]["decision"] == "APPROVE"
    finally:
        s.close()


def test_sse_replay(service, cid, pending):
    events = replay(service.sessions, cid, A.ADMIN_AUDIT)
    assert events[-1].type == "HUMAN_INTERRUPT"
    assert replay(service.sessions, cid, A.ADMIN_AUDIT, events[-2].id) == events[-1:]
    private = replay(service.sessions, cid, A.MERCHANT_PRIVATE)
    assert not any(
        e.audience_scope in (A.ADMIN_AUDIT, A.BUYER_PRIVATE) for e in private
    )
    assert [e.type for e in private][1:3] == ["PROVISIONAL_DRAFT", "FINAL_COMMITTED"]


@pytest.mark.parametrize("failure", ["timeout", "block", "invalid", "repair"])
def test_critic_and_repair(service, cid, frozen, failure):
    calls = []

    def provider(role, snapshot, tail):
        calls.append(role)
        raw = offline_response(role, snapshot, tail)
        if role == "critic":
            if failure == "timeout":
                raise TimeoutError
            if failure == "block":
                raw["blocking_objections"] = ["missing"]
        elif failure == "invalid" or (failure == "repair" and len(calls) == 1):
            raw["recommended_refund_amount"] = 99999
        return raw

    service.gateway.provider = provider
    result = service.adjudicate(cid)
    if failure == "repair":
        assert result["status"] == "VERIFIED" and calls == [
            "draft",
            "draft",
            "critic",
            "draft",
        ]
        assert (
            service.detail(cid)["assessment"]["route"]["features"][
                "repair_triggered_flag"
            ]
            == 1
        )
    else:
        assert result["status"] == "MANUAL_REVIEW_REQUIRED" and not result["draft_hash"]
        if failure == "invalid":
            assert calls == ["draft", "draft"]


def test_timeout(service):
    cid = service.create(
        OrderSnapshot(title="书", issue="货损", order_amount=50, requested_amount=20)
    )["id"]
    service.turn(cid, PartyRole.BUYER, "缺页", "a")
    with pytest.raises(Conflict):
        service.freeze_on_timeout(cid)
    with service.write(cid) as (_, c):
        c.deadline = utcnow() - timedelta(seconds=1)
    assert service.freeze_on_timeout(cid)["dossier"]["respondent_timeout"]


def test_parallel_barrier_filters_branch_inputs(service, monkeypatch):
    import threading

    from app.workflows import graphs

    barrier = threading.Barrier(3, timeout=4)
    seen = {}

    def wrap(name):
        original = getattr(graphs, name)

        def run(state, *args):
            seen[name] = set(state)
            barrier.wait()
            return original(state, *args)

        return run

    for name in ["order_logistics_verifier", "artifact_verifier", "policy_retriever"]:
        monkeypatch.setattr(graphs, name, wrap(name))
    graph = graphs.verification_graph(service.rag)
    inputs = {
        "order": OrderSnapshot(
            title="测试", issue="丢件", order_amount=100, requested_amount=80
        ).model_dump(mode="json"),
        "items": [],
        "respondent_timeout": False,
        "as_of": "2026-06-01",
    }
    result = graph.invoke(inputs)
    assert result["content_hash"] == digest(result["dossier"])
    assert seen == {
        "order_logistics_verifier": {"order", "respondent_timeout"},
        "artifact_verifier": {"order", "items"},
        "policy_retriever": {"order", "as_of"},
    }


def test_checkpoint_reconciliation_after_crash_before_commit(settings):
    from app.db.models import Case

    s = DisputeOrchestrationService(settings)
    cid = s.seed_demo()["id"]
    frozen = s.freeze(cid)
    with s.sessions() as db:
        config = thread(db.get(Case, cid).thread_id)
    s.judgment.invoke({"dossier": frozen["dossier"], "case_id": cid}, config)
    s.close()
    s = DisputeOrchestrationService(settings)
    try:

        def unexpected(*args):
            pytest.fail("model repeated after crash")

        s.gateway.provider = unexpected
        assert s.adjudicate(cid)["status"] == "VERIFIED"
        assert len(s.detail(cid)["chain"]) == 3
    finally:
        s.close()


def test_deadline_sweep(service):
    cid = service.create(
        OrderSnapshot(
            title="冰箱", issue="未送达", order_amount=2800, requested_amount=200
        )
    )["id"]
    service.turn(cid, PartyRole.BUYER, "未到货", "deadline")
    with service.write(cid) as (_, c):
        c.deadline = utcnow() - timedelta(minutes=1)
    service.freeze_expired()
    service.freeze_expired()
    case = service.detail(cid)
    assert (
        case["state"] == "ADJUDICATION_FROZEN"
        and case["dossier"]["payload"]["respondent_timeout"]
    )


def test_never_pass_private_notes_to_joint_model(service, cid):
    service.turn(cid, PartyRole.BUYER, "内部联系备注勿公开", "private")
    service.freeze(cid)

    def model(role, snapshot, tail):
        assert "内部联系备注勿公开" not in str((snapshot, tail))
        return dict(
            offline_response(role, snapshot, tail), rationale="内部联系备注勿公开"
        )

    service.gateway.provider = model
    assert service.adjudicate(cid)["status"] == "MANUAL_REVIEW_REQUIRED"
    assert not service.detail(cid)["chain"]
    assert service.detail(cid)["assessment"]["rewards"][-1]["violations"] == [
        "private_leak"
    ]
