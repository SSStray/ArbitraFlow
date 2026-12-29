"""Measure source navigation on existing full dossiers, without trial answers."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from app.assist import Task, analyze
from app import investigator
from app.router import choose_tool
from evals.route_unseen import QUERIES
from evals.score import compare
from evals.rsi import write_new


def counts(rows,mode):
    positive = [r for r in rows if r["expected"]]
    negatives = [r for r in rows if not r["expected"]]
    times = sorted(r[mode+"_ms"] for r in rows)
    return dict(correct=sum(r[mode]==r["expected"] for r in positive),
                wrong=sum(bool(r[mode]) and r[mode]!=r["expected"] for r in positive),
                abstain=sum(not r[mode] for r in positive),
                false_routes=sum(bool(r[mode]) for r in negatives), n=len(positive), negatives=len(negatives),
                p50_ms=round(median(times),3),p90_ms=round(times[int((len(times)-1)*.9)],3))


def analyze_routes(rows):
    positive = [r for r in rows if r["expected"]]
    summary = {mode:counts(rows,mode) for mode in ("rules","model","combined")}
    summary["routing"]=dict(Counter(r["via"] for r in rows))
    def losses(key):
        return [dict(family=r["query"],candidates=r["count"],reads=int(r[key]!=r["expected"])) for r in positive]
    paired = compare(losses("rules"),losses("combined"))
    introduced=sum(not r["expected"] and not r["rules"] and bool(r["combined"]) for r in rows)
    b,c=summary["rules"],summary["combined"]
    eligible=(c["correct"]>b["correct"] and paired["losses"]==0 and introduced==0
              and c["correct"]-b["correct"]>c["wrong"]-b["wrong"])
    return dict(summary=summary,paired=paired,added_false_routes=introduced,automatic_navigation=eligible)


def run(fixtures):
    lookup = {f["family"]:Task.model_validate(f["task"]) for f in fixtures}
    investigator.load_model()
    rows=[]
    for label,items in QUERIES.items():
        for code,query in items:
            original=lookup[code]
            record=dict(query=query,case=code,expected="" if label=="unknown" else label)
            for mode in ("rules","combined"):
                task=original.model_copy(update={"mode":"rules" if mode=="rules" else "assist","focus":query})
                start=perf_counter_ns()
                result=analyze(task)
                record[mode+"_ms"]=round((perf_counter_ns()-start)/1e6,4)
                plan=result["plan"]
                options={s["tool"]:s["refs"] for s in result["steps"]}
                target=plan["route"]["tool"]
                assert not target or options[target]
                record[mode]=target
                record["via"]=plan["route"]["via"]
            record["count"]=len(options)
            start=perf_counter_ns()
            record["model"]=choose_tool(query,options,investigator.choose)
            record["model_ms"]=round((perf_counter_ns()-start)/1e6,4)
            rows.append(record)
        print(label,len(rows),flush=True)
    if len({row["query"] for row in rows})!=len(rows):
        raise ValueError("Duplicate queries")
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    rows=run(json.loads(args.fixtures.read_text(encoding="utf-8")))
    result=analyze_routes(rows)
    write_new(args.out,"routes.json",dict(**result,rows=rows))
    print(result)
