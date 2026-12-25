import secrets
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_evidence_and_rag import pdf, png

from app.db.models import HumanReview
from app.main import create_app
from app.schemas.domain import utcnow


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def key(value):
    return {"Idempotency-Key": value}


def create(client):
    body = {
        "order": {
            "title": "帆布包",
            "issue": "商品破损",
            "order_amount": 149,
            "requested_amount": 30,
        }
    }
    case = client.post("/api/cases", json=body).json()
    assert case["state"] == "INTAKE_INITIATOR"
    return "/api/cases/" + case["id"], case


def test_full_cycle(client):
    path, _case = create(client)
    for role, next_stage in [
        ("BUYER", "INTAKE_COUNTERPARTY"),
        ("MERCHANT", "EVIDENCE_COLLECTION"),
    ]:
        body = {"actor_role": role, "text": role + "_PRIVATE_NOTE"}
        response = client.post(path + "/turns", json=body, headers=key(role))
        assert response.json()["state"] == next_stage
        assert (
            client.post(path + "/turns", json=body, headers=key(role)).json()
            == response.json()
        )
        assert (
            client.post(
                path + "/turns", json=dict(body, text="changed"), headers=key(role)
            ).status_code
            == 409
        )
    assert "MERCHANT_PRIVATE_NOTE" not in client.get(path + "?scope=BUYER_PRIVATE").text
    for file in [("x.png", png(), "image/png"), ("x.pdf", pdf(), "application/pdf")]:
        res = client.post(
            path + "/evidence", files={"file": file}, data={"actor_role": "BUYER"}
        )
        assert res.status_code == 200 and res.json()["parsed"]["mime"] == file[-1]
    assert (
        client.post(
            path + "/evidence", json={"actor_role": "MERCHANT", "text": "已核查"}
        ).status_code
        == 200
    )
    assert client.post(path + "/freeze").status_code == 200
    assert client.get(path).json()["state"] == "ADJUDICATION_FROZEN"
    c = client.post(path + "/adjudicate").json()
    assert c["state"] == "HUMAN_REVIEW"
    r = {
        "decision": "MODIFY_AND_APPROVE",
        "amount": 28,
        "draft_hash": c["draft_hash"],
        "fencing_token": c["fencing_token"],
    }
    assert (
        client.post(
            path + "/review", json=dict(r, amount=30.01), headers=key("over-request")
        ).status_code
        == 409
    )
    review = client.post(path + "/review", json=r, headers=key("review")).json()
    assert (
        review.pop("decision") == "MODIFY_AND_APPROVE"
        and review["draft_hash"] != r["draft_hash"]
    )
    assert (
        client.post(
            path + "/review", json=dict(r, amount=27), headers=key("review")
        ).status_code
        == 409
    )
    executed = client.post(path + "/execute", json=review, headers=key("pay"))
    assert executed.json()["receipt"]["amount"] == 28
    assert (
        client.post(path + "/execute", json=review, headers=key("pay")).json()
        == executed.json()
    )
    assert (
        client.post(
            path + "/execute", json=dict(review, review_id=0), headers=key("pay")
        ).status_code
        == 409
    )
    assert client.get(path).json()["state"] == "EXECUTED"
    events = client.get(path + "/events?follow=false", headers={"Last-Event-ID": "1"})
    assert "event: RUN_FINISHED" in events.text and "id: 1\n" not in events.text
    traces = client.get(path + "/traces")
    assert "prefix_hash" in traces.text and "PRIVATE_NOTE" not in traces.text
    assert client.get("/api/bandit/metrics").json()["observations"] == 1


def test_admin_expire_approval(client):
    case = client.post("/api/cases/seed-demo").json()
    path = "/api/cases/" + case["id"]
    client.post(path + "/freeze")
    pending = client.post(path + "/adjudicate").json()
    request = {
        "decision": "APPROVE",
        "draft_hash": pending["draft_hash"],
        "fencing_token": pending["fencing_token"],
    }
    approved = client.post(path + "/review", json=request, headers=key("first")).json()
    assert client.post(path + "/expire-approval").status_code == 409
    svc = client.app.state.service
    with svc.write(case["id"]) as (db, _):
        db.get(HumanReview, approved["review_id"]).expires_at = utcnow() - timedelta(
            seconds=1
        )
    party = {"Authorization": "Bearer " + case["party_tokens"]["BUYER_PRIVATE"]}
    assert client.post(path + "/expire-approval", headers=party).status_code == 403
    response = client.post(path + "/expire-approval")
    assert response.status_code == 200
    assert response.json()["status"] == "VERIFIED"
    assert response.json()["fencing_token"] == approved["fencing_token"] + 1
    assert client.post(path + "/expire-approval").status_code == 409
    request["fencing_token"] = response.json()["fencing_token"]
    renewed = client.post(path + "/review", json=request, headers=key("second")).json()
    assert renewed.pop("decision") == "APPROVE"
    assert (
        client.post(path + "/execute", json=renewed, headers=key("pay")).status_code
        == 200
    )
    assert client.post(path + "/expire-approval").status_code == 409


def test_mcp_seed(client):
    c = client.post("/api/cases/seed-demo").json()
    path = "/api/cases/" + c["id"] + "/mcp/call"
    assert len(client.get("/api/mcp/tools").json()["tools"]) == 4
    assert (
        client.post(path, json={"actor_role": "BUYER", "name": "execute"}).status_code
        == 403
    )
    meta = client.post(
        path, json={"actor_role": "BUYER", "name": "evidence_metadata"}
    ).json()
    assert len(meta["structuredContent"]["result"]) == 1


def test_authentication(settings):
    settings.admin_token = SecretStr(secrets.token_urlsafe())
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/cases").status_code == 403
        client.headers["Authorization"] = (
            "Bearer " + settings.admin_token.get_secret_value()
        )
        path, c = create(client)
        client.headers["Authorization"] = "Bearer " + c["party_tokens"]["BUYER_PRIVATE"]
        assert client.get(path + "?scope=BUYER_PRIVATE").status_code == 200
        for suffix in (
            "",
            "?scope=MERCHANT_PRIVATE",
            "/events?follow=false",
            "/traces",
        ):
            assert client.get(path + suffix).status_code == 403
        assert (
            client.post(
                path + "/turns",
                json={"actor_role": "MERCHANT", "text": "fake"},
                headers=key("try"),
            ).status_code
            == 403
        )


@pytest.mark.parametrize(
    "decision,state",
    [
        ("REJECT", "REJECTED"),
        ("ESCALATE_MANUAL", "ESCALATED_MANUAL"),
        ("REQUEST_MORE_EVIDENCE", "EVIDENCE_COLLECTION"),
    ],
)
def test_nonapproval(client, decision, state):
    c = client.post("/api/cases/seed-demo").json()
    path = "/api/cases/" + c["id"]
    client.post(path + "/freeze")
    case = client.post(path + "/adjudicate").json()
    request = {
        "decision": decision,
        "draft_hash": case["draft_hash"],
        "fencing_token": case["fencing_token"],
    }
    response = client.post(path + "/review", json=request, headers=key("decide")).json()
    response.pop("decision")
    assert client.get(path).json()["state"] == state
    assert (
        client.post(path + "/execute", json=response, headers=key("bad")).status_code
        == 409
    )
    if decision == "REQUEST_MORE_EVIDENCE":
        assert client.post(path + "/freeze").status_code == 200
        assert client.post(path + "/adjudicate").json()["state"] == "HUMAN_REVIEW"
