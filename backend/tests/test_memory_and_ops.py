import ast
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.harness.context_lens import ContextLens
from app.harness.profile import AgentProfile, LoopBudget, intake_profile
from app.main import create_app
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import CaseState as S
from app.schemas.domain import PartyRole


def test_scoped_memory_compaction_and_isolation():
    profile = AgentProfile(
        "intake",
        frozenset({S.EVIDENCE_COLLECTION}),
        frozenset({A.BUYER_PRIVATE}),
        budget=LoopBudget(max_turns=3, max_context_chars=260, max_memory_chars=180),
    )
    sources = [
        {"sender": "MERCHANT", "text": "MERCHANT_TOP_SECRET_NOTE", "audience_scope": A.MERCHANT_PRIVATE},
        *({"sender": "BUYER", "text": f"买家第 {i} 轮补充：说明配件缺失情况", "audience_scope": A.BUYER_PRIVATE} for i in range(1, 7)),
    ]
    window = ContextLens.build_scoped_memory(profile, A.BUYER_PRIVATE, sources)
    assert len(window["recent"]) == 3
    assert window["stats"]["compacted_turns"] == 3
    assert window["stats"]["recent_turns"] == 3
    assert "MERCHANT_TOP_SECRET_NOTE" not in window["memory_summary"]
    assert all("MERCHANT" not in m["text"] for m in window["recent"])
    assert len(window["memory_summary"]) <= 180
    assert "买家第 1 轮补充" in window["memory_summary"]
    assert window["recent"][-1]["text"].startswith("买家第 6 轮补充")


def test_intake_traces_record_numeric_memory_stats_and_outbox_ops(settings):
    with TestClient(create_app(settings)) as client:
        case = client.post("/api/cases/seed-demo").json()
        cid = case["id"]

        for i in range(6):
            res = client.post(
                f"/api/cases/{cid}/turns",
                headers={"Idempotency-Key": f"mem-turn-{i}-{uuid4().hex}"},
                json={"actor_role": "BUYER", "text": f"追问说明第 {i} 轮：已核对运单与外箱照片"},
            )
            assert res.status_code == 200

        traces = client.get(f"/api/cases/{cid}/traces").json()
        intake_spans = [t for t in traces if t["name"] == "intake"]
        assert intake_spans
        last_attrs = intake_spans[-1]["attributes"]
        assert last_attrs["compacted_turns"] > 0
        assert last_attrs["recent_turns"] == intake_profile(PartyRole.BUYER).budget.max_turns
        assert last_attrs["context_budget_chars"] == 3200
        assert "追问说明" not in str(traces)

        assert client.post(f"/api/cases/{cid}/freeze").status_code == 200
        outbox = client.get("/api/ops/outbox").json()
        assert outbox["total"] >= 1
        assert sum(outbox["counts"].values()) == outbox["total"]
        assert outbox["recent"][0]["routing_key"] in (
            "case.frozen",
            "case.evidence.uploaded",
        )

        replay = client.post("/api/ops/outbox/replay").json()
        assert "replayed" in replay and "broker_status" in replay


def test_backend_layering_boundaries():
    app_root = Path(__file__).resolve().parents[1] / "app"
    forbidden = {
        "schemas": ("app.api", "app.workflows", "app.infra"),
        "harness": ("app.api",),
        "rag": ("app.api", "app.workflows"),
    }
    for layer, blocked_prefixes in forbidden.items():
        for py_file in (app_root / layer).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                else:
                    continue
                for mod in names:
                    assert not mod.startswith(blocked_prefixes), (
                        f"Layer violation in {py_file.name}: imports {mod}"
                    )


def test_pre_arbitration_history_and_scoped_evidence_image_preview(settings):
    with TestClient(create_app(settings)) as client:
        case = client.post("/api/cases/seed-demo").json()
        cid = case["id"]
        snap = case["snapshot"]
        assert snap["claim_type"] == "partial_refund"
        assert snap["merchant_offer_amount"] == 0
        assert len(snap["negotiation_history"]) >= 4
        assert len(case["evidence"]) == 2

        buyer_ev = next(
            e for e in case["evidence"] if e["audience_scope"] == "BUYER_PRIVATE"
        )
        merchant_ev = next(
            e for e in case["evidence"] if e["audience_scope"] == "MERCHANT_PRIVATE"
        )
        assert buyer_ev["item"]["kind"] == "image"
        assert merchant_ev["item"]["kind"] == "image"
        assert buyer_ev["item"]["observed_tracking"] == "SF52006177"
        assert merchant_ev["item"]["observed_tracking"] == "SF52006178"

        # Admin audit can preview both party evidence images
        res_admin = client.get(
            f"/api/cases/{cid}/evidence/{buyer_ev['item']['id']}/content"
        )
        assert res_admin.status_code == 200
        assert res_admin.headers["content-type"] == "image/png"
        assert res_admin.headers["x-content-type-options"] == "nosniff"
        assert res_admin.content.startswith(b"\x89PNG\r\n\x1a\n")

        # Buyer scope can view buyer image but is denied merchant image
        buyer_hdr = {
            "Authorization": f"Bearer {case['party_tokens']['BUYER_PRIVATE']}"
        }
        assert (
            client.get(
                f"/api/cases/{cid}/evidence/{buyer_ev['item']['id']}/content?scope=BUYER_PRIVATE",
                headers=buyer_hdr,
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/cases/{cid}/evidence/{merchant_ev['item']['id']}/content?scope=BUYER_PRIVATE",
                headers=buyer_hdr,
            ).status_code
            == 403
        )

