from dataclasses import asdict
from pathlib import Path
import csv
import json

import pytest

from app import ranking
from evals.feedback import load_reviewed
from evals.benchmark import is_clean
from evals.rsi import improve, evaluate, prepare, write_new
from evals.score import compare, summarize, gate
from evals.scenes import fit, validation
from evals.unseen import final


ARTIFACTS = Path(__file__).resolve().parents[2] / "docs" / "experiments" / "v4"


def test_pinned_model_matches_training_trace_and_rolls_back(tmp_path):
    original = ranking.ARTIFACT.read_bytes()
    train, hold = prepare(fit()), prepare(validation())
    winner, trace = improve(train, hold)
    assert len(train)==192 and len(hold)==120
    assert asdict(winner)==json.loads(original)
    assert trace==json.loads((ARTIFACTS/"selection.json").read_text())["history"]
    assert trace[0]["picked"]==4 and trace[1]["picked"] is None
    assert all(c["rejected"] for c in trace[1]["candidates"])
    assert set(trace[1]["training_error_families"]) < set(trace[0]["training_error_families"])
    write_new(tmp_path,"one.json",asdict(winner))
    with pytest.raises(FileExistsError):
        write_new(tmp_path,"one.json",{})
    assert ranking.ARTIFACT.read_bytes()==original


def test_no_overlap_or_unbounded_loop():
    with pytest.raises(ValueError):
        improve([], [], rounds=5)
    with pytest.raises(ValueError):
        improve(prepare(fit()),prepare(fit()))
    assert is_clean(final(),fit()+validation())
    assert not is_clean(final(),final())


def test_offline_result_is_recomputable():
    artifact=json.loads((ARTIFACTS/"benchmark.json").read_text())
    with (ARTIFACTS/"observations.csv").open(newline="") as stream:
        observations=list(csv.DictReader(stream))
    assert len(observations)==768
    groups=prepare(final())
    for key in ("input","rules","learned","qwen"):
        rows=[{**r,**{k:int(r[k]) for k in ("reads","candidates","top1","top3","wrong","missed")}}
              for r in observations if r["mode"]==key]
        assert summarize(rows)==artifact["summary"][key]["scores"]
        if key in ("rules","learned"):
            rerun=evaluate(groups,ranking.deployed() if key=="learned" else None)
            assert all(all(row[k]==v for k,v in actual.items())
                       for row,actual in zip(rows,rerun,strict=True))
    base=evaluate(groups,None)
    model=evaluate(groups,ranking.deployed())
    assert gate(summarize(base),summarize(model))==[]
    assert compare(base,model)==artifact["paired"]["ALL"]
    assert compare(base,base)["sign_p_two_sided"]==1


def test_measured_regression_stops_feedback_iteration():
    cases=load_reviewed(ARTIFACTS/"practice-feedback.json")
    parent=ranking.deployed()
    candidate,trace=improve(prepare(fit()+cases),prepare(validation()),parent=parent,reviewed=prepare(cases))
    assert candidate is parent
    assert len(trace)==1
    assert all("RETURN_regression" in r["rejected"] and r["review_reads"]==[1]
               for r in trace[0]["candidates"])
    assert trace==json.loads((ARTIFACTS/"feedback-selection.json").read_text())["history"]


def test_duplicate_or_altered_examples_do_not_change_weight(tmp_path):
    raw=json.loads((ARTIFACTS/"practice-feedback.json").read_text(encoding="utf-8"))
    item=raw["cases"][0]
    raw["cases"].append(item)
    data=tmp_path/"data.json"
    data.write_text(json.dumps(raw))
    assert len(load_reviewed(data))==1
    item["task"]["sources"][0]["body"]="新的未知数据"
    data.write_text(json.dumps(raw))
    with pytest.raises(ValueError,match="practice"):
        load_reviewed(data)


def test_reject_invalid_or_unreviewed_model(tmp_path,monkeypatch):
    copy=tmp_path/"model.json"
    artifact=json.loads(ranking.ARTIFACT.read_text(encoding="utf-8"))
    with monkeypatch.context() as m:
        m.setattr(ranking,"ARTIFACT",copy)
        for altered in ("[]",json.dumps({**artifact,"scale":8})):
            copy.write_text(altered)
            ranking.deployed.cache_clear()
            assert ranking.deployed() is None
        for invalid in ({"scale":-1},{"width":1.5},{"payments":True},{"weights":{"RETURN":{"PAY":3}}}):
            with pytest.raises(ValueError):
                ranking.parse_policy({**artifact,**invalid})
    ranking.deployed.cache_clear()
    assert ranking.deployed().name=="af-rank-1"
