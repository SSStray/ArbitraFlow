from csv import DictWriter
import json
from pathlib import Path

import pytest

from app import investigator
from app.assist import Task,Source,classify
from app.router import by_rule,semantic_route,order_documents
from evals.route_audit import analyze_routes
from evals.trials import FIELDS,load,summarize


AUDIT=Path(__file__).resolve().parents[2]/"docs"/"experiments"/"v4"


def test_route_requires_agreement_and_valid_category():
    labels=["pricing","conversation"]
    query="这双当时掏了多少钱"
    assert by_rule(query,labels).via=="none"
    def stable(question,options):
        assert query in question and "refund" not in options
        return "pricing"
    assert semantic_route(query,labels,stable).via=="qwen"
    assert semantic_route(query,labels,lambda q,t:list(t)[1]).via=="abstain"
    assert not semantic_route(query,labels,lambda q,t:"pay").tool


def test_no_model_calls_for_exact_rule_absent_source_or_manual_arm(monkeypatch,tmp_path):
    def src(i,k,t):
        return Source(id=i,type=k,label=k,body=t)
    task=Task(kind="PRICE",dossier=1,line="K-42",sources=[
        src("1","BUYER","K-42 平台券叠加保价吗"),src("2","SHOP","平台券不算"),
        src("3","ORDER","K-42 实付399元")])
    def unused(*_):
        pytest.fail("Model should not have been invoked")
    for query,key in [("找一下订单","pricing"),("上轮补证",""),("直接退款",""),("调取入库记录","")]:
        task.focus=query
        out=investigator.investigate(task,classify,unused)
        assert out["plan"]["route"]["tool"]==key
        assert not out["plan"]["modelFallback"]
    task.focus="这双当初掏了多少钱"
    task.mode="rules"
    assert not investigator.investigate(task,classify,unused)["plan"]["route"]["tool"]
    task.mode="assist"
    monkeypatch.setattr(investigator,"MODEL",tmp_path/"absent")
    out=investigator.investigate(task,classify)
    assert out["plan"]["modelFallback"] and out["engine"]=="rules"
    out=investigator.investigate(task,classify,lambda *args:"pricing")
    assert out["plan"]["route"]=={"tool":"pricing","via":"qwen"}
    assert out["steps"][0]["refs"]==["3"]
    assert out["modelTopic"] is None


@pytest.mark.parametrize("tool,query,expected", [
    ("pricing","现在待付一共多少钱","preview"),
    ("pricing","原单实付是否抵扣优惠","original"),
    ("refund","查已作废的价保申请","void"),
    ("refund","查原路退款流水","settled"),
    ("parcel","过秤时计费重是多少","weight"),
    ("parcel","两份售后申请写了哪个单号","request"),
])
def test_document_routing_preserves_every_alternative(tool,query,expected):
    data={"pricing":[("original","ORDER","实付订单"),("preview","CART","结算预览")],
          "refund":[("settled","REFUND","店铺直降退回成功"),("void","REFUND","已撤销，未出款")],
          "parcel":[("request","PARCEL","退货申请"),("weight","PARCEL","揽收底单")]}
    documents=[Source(id=i,type=k,label=t,body=t) for i,k,t in data[tool]]
    original=[s.id for s in documents]
    ordered=order_documents(tool,query,documents)
    assert ordered[0].id==expected
    assert sorted(s.id for s in ordered)==sorted(original)
    assert [s.id for s in documents]==original
    assert order_documents(tool,"",documents)==documents


def test_dashboard_reads_recorded_experiments():
    route=json.loads((AUDIT/"routes.json").read_text(encoding="utf-8"))
    summary=json.loads((AUDIT/"validation-summary.json").read_text(encoding="utf-8"))
    details=route.pop("rows")
    assert analyze_routes(details)==route
    assert summary["lookup"]==route["summary"]
    assert summary["correctGainCI"]==[-x for x in reversed(route["paired"]["ci95"])]
    assert summary["dossiers"]==json.loads((AUDIT/"workflow.json").read_text())["summary"]


def test_recorded_links_require_a_complete_target_and_real_response():
    raw=json.loads((AUDIT/"source-links-final.json").read_text(encoding="utf-8"))
    ordered=json.loads((AUDIT/"source-links.json").read_text(encoding="utf-8"))
    before=json.loads((AUDIT/"source-links-before.json").read_text(encoding="utf-8"))
    dashboard=json.loads((AUDIT/"validation-summary.json").read_text(encoding="utf-8"))
    assert dashboard["links"]==raw["summary"]
    original={(r["arm"],r["query"]):r for r in before["log"]}
    reordered={(r["arm"],r["query"]):r for r in ordered["log"]}
    answers={}
    for row in raw["log"]:
        key=row["arm"],row["query"]
        assert key not in answers
        answers[key]=row
        prev=original[key]
        assert row["code"]==prev["code"] and row["target"]==prev["target"]
        assert row["tool"]==prev["tool"] and set(reordered[key]["buttons"])==set(prev["buttons"])
        if row["buttons"]!=reordered[key]["buttons"]:
            assert row["code"]=="R04-C" and row["tool"]=="intake"
            assert set(prev["buttons"])<set(row["buttons"])
        assert not reordered[key]["hit"] or row["hit"]
        correct=row["tool"]==row["expected"] and bool(row["target"])
        assert row["hit"]==(correct and set(row["target"])<=set(row["buttons"]))
        assert row["first"]==(correct and row["buttons"][0] in row["target"])
        assert not prev["first"] or row["first"]
        assert row["ms"]>0 and (row["via"]=="blocked" or row["ms"]+1>=row["assistantMs"])
    assert len(answers)==len(original)==160
    for arm in "BC":
        rows=[r for r in answers.values() if r["arm"]==arm]
        result=raw["summary"][arm]
        assert sum(r["hit"] for r in rows)==result["exact"]
        assert sum(r["first"] for r in rows)==result["first"]
        assert sum(len(r["buttons"]) for r in rows)==result["links"]
        assert round(sum(r["ms"] for r in rows),1)==result["totalMs"]
        assert not any(r["buttons"] for r in rows if not r["expected"])
    assert all(not r["hit"] or answers["C",q]["hit"] for (a,q),r in answers.items() if a=="B")


def test_repeated_trials_are_clustered_and_failed_tools_stay_in_group(tmp_path):
    raw=[]
    for repeat in (1,2,3):
        for arm,ms in zip("ABC",(200,170,150)):
            raw.append(dict(round=repeat,arm=arm,participant="desk"+arm,scenario="P04-A",elapsedMs=500,
                            activeMs=ms,firstMs=40,resumed="true" if repeat==3 and arm=="A" else "false",
                            interrupted="false",matched="true",finalMatched="true",keyEvidence="true",
                            requests=int(arm!="A"),redundant=0,failed=int(arm=="C"),ranker="rules",
                            firstUseful="true" if arm=="B" else "false",reports=int(arm!="A"),lookups=int(arm=="C"),
                            modelCalls=0,semanticHits=0,abstained=int(arm=="C"),viewed=int(arm!="A"),adopted=0))
    result=tmp_path/"trial.csv"
    with result.open("w",encoding="utf-8-sig",newline="") as file:
        writer=DictWriter(file,FIELDS)
        writer.writeheader()
        writer.writerows(raw)
    stats=summarize(load(result))
    assert stats["complete_triples"]==2 and stats["excluded_or_pending"]==1
    assert stats["assigned_arms"]["C"]["with_failure"]==2
    assert stats["assigned_arms"]["C"]["with_qwen"]==0
    assert stats["assigned_arms"]["C"]["unrouted"]==2
    assert stats["assigned_arms"]["A"]["first_useful_rate"] is None
    assert stats["by_scenario"]["P04-A"]["B"]["first_useful_rate"]==1
    assert stats["submitted_by_arm"]["C"]==dict(submitted=3,skipped=0,resumed=0,unpaired=1)
    assert stats["submitted_by_arm"]["A"]==dict(submitted=3,skipped=0,resumed=1,unpaired=0)
    comparison=stats["paired"]["C_minus_B_ms"]
    assert comparison["families"]==1 and comparison["mean_delta"]==-20
    assert stats["paired"]["C_minus_A_ms"]["mean_delta"]==-50
    observations=list(load(result))
    observations[0]["activeMs"]=100
    assert summarize(observations)["assigned_arms"]["A"]["p90_active_ms"]==190
    observations[6]["interrupted"]=True
    skipped=summarize(observations)
    assert skipped["submitted_by_arm"]["A"]==dict(submitted=3,skipped=1,resumed=1,unpaired=0)
    assert skipped["interrupted_or_resumed_by_arm"]["A"]==1
    with pytest.raises(ValueError,match="Duplicate"):
        summarize(list(load(result))*2)
    raw[0]["modelCalls"]=1
    with result.open("w",encoding="utf-8-sig",newline="") as file:
        writer=DictWriter(file,FIELDS)
        writer.writeheader()
        writer.writerows(raw)
    with pytest.raises(ValueError,match="Inconsistent"):
        list(load(result))
