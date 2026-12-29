import pytest
from fastapi.testclient import TestClient

from app.assist import app, classify, Task
from app import investigator

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_model(monkeypatch, tmp_path):
    monkeypatch.setattr(investigator, "MODEL", tmp_path / "no-model.gguf")


def doc(uid, kind, body):
    return {"id":uid,"type":kind,"label":"记录","body":body}


def price(body):
    return {"dossier":1, "kind":"PRICE", "line":"SKU-77", "sources":[
        doc("any","BUYER","SKU-78 这双平台券呢？"),doc("else","SHOP","平台券也补"),
        doc("first","BUYER","SKU-77 双十一平台的券也算吗？"),doc("second","SHOP",body),
        doc("last","BUYER","赠品可以换吗？"),doc("unrelated","SHOP","赠品不参与"),
        doc("money","ORDER","SKU-77 实付399元"),doc("repaid","REFUND","SKU-77 原路到账60元")]}


@pytest.mark.parametrize("reply,expected", [
    ("算的，平台券也算。","INCLUDED"), ("也补，赠品不参与。","INCLUDED"),
    ("平台发的券不算，我们只补店铺直接降价的部分。","EXCLUDED"),
    ("放心下单，双十一买贵了我们补差。","UNCLEAR")])
def test_price_scope(reply,expected):
    data = price(reply)
    for offset in (0, 7, 19):
        for i, row in enumerate(data["sources"]):
            row["id"] = f"x{(i*13+offset)%47}"
        report = client.post("/internal/v1/analyses", json=data).json()
        assert report["engine"] == "rules" and report["topic"] == expected
        cited = {r["id"]:r["body"] for r in report["citations"]}
        assert cited[data["sources"][3]["id"]] == reply
        assert data["sources"][2]["id"] in cited


def test_parcel_and_versioned_supplement():
    data = {"dossier":1,"kind":"RETURN","line":"PT-12","tracking":"RP-91","sources":[
        doc("noise1","INTAKE","RP-910 面单连续，补扫 PT-12"),
        doc("a","PARCEL","RP-91 计费 1kg"),doc("b","INTAKE","RP-91 签收"),
        doc("c","INTAKE","RP-91 录像起始时面单不可见"),
        doc("noise2","INTAKE","RP-92 面单连续且已补扫 PT-12")]}
    data["sources"].append(dict(doc("label-only","PARCEL","两笔申请同一个运单"),label="退货单 · RP-91"))
    report = client.post("/internal/v1/analyses",json=data).json()
    assert report["topic"] == "MISSING_LINK"
    assert {s["id"] for s in report["citations"]} == {"a","b","c","label-only"}
    data["sources"].append(doc("d","MERCHANT_NOTE","RP-91 连续可见，补扫 PT-12"))
    report = client.post("/internal/v1/analyses",json=dict(data,dossier=2)).json()
    assert report["topic"] == "SCAN_CONFLICT" and report["dossier"] == 2
    assert classify("RETURN","RP-91 复核补扫 PT-123",tracking="RP-91",line="PT-12")=="CHECK_SEQUENCE"


def test_model_observes_tool_output_and_never_overrides_rules():
    task = Task(**price("放心买"))
    calls = []
    def choose(prompt, tools):
        calls.append(prompt)
        return ["refund","pricing","EXCLUDED"][len(calls)-1]
    report = investigator.investigate(task, classify, choose)
    assert "原路到账" in calls[1] and "SKU-77 双十一" in calls[2] and "放心买" in calls[2]
    assert report["modelTopic"]=="EXCLUDED" and report["topic"]=="UNCLEAR"
    assert not {"amount","decision","result"}.intersection(report)
    assert investigator.investigate(task, classify, lambda *_:"pay")["engine"] == "rules"


def test_no_labels_no_business_commands_or_incomplete_sources():
    data = price("退")
    for extra in [{"amount":40},{"scenario":"P01-A"},{"scoringKey":["second"]},{"sources":data["sources"][:1]}]:
        assert client.post("/internal/v1/analyses",json={**data,**extra}).status_code==422
    assert client.post("/execute",json=data).status_code==404


def test_scope_of_negation_and_new_wording():
    assert classify("PRICE","先扣掉平台消费券再核算差额")=="EXCLUDED"
    assert classify("RETURN","BY-5 面单连续，未见 K-4 补扫",tracking="BY-5",line="K-4")=="CHECK_SEQUENCE"
    assert classify("RETURN","BY-5 面单可见，K-4 已补登入库",tracking="BY-5",line="K-4")=="SCAN_CONFLICT"
    assert classify("RETURN","BY-5 运单号被胶带遮住，K-4 补扫",tracking="BY-5",line="K-4")=="MISSING_LINK"
