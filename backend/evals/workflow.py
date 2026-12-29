"""Audit the complete, aliased workbench dossiers exported by EvidenceFixturesTest."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from app.assist import Task, analyze
from evals.feedback import PRACTICE, fingerprint
from evals.rsi import write_new


def material_rank(result, gold):
    seen = set()
    reads = None
    groups = result["plan"]["groups"]
    linked = any("HANDOFF" in g["flags"] for g in groups)
    opened = set()
    for i,g in enumerate(groups):
        if (not linked and i == 0) or set(g["flags"]) & {"HANDOFF", "REVERSAL", "CORRECTION"}:
            opened.update(g["refs"])
        seen.update(g["refs"])
        if gold <= seen and reads is None:
            reads = i+1
    return dict(reads=reads or len(groups)+1, visible=gold <= opened, first=reads == 1,
                count=len(groups), missing=not gold <= seen)


def audit(fixtures, repeats=15):
    if len(fixtures) != 18 or len({v["family"] for v in fixtures}) != 18:
        raise ValueError("Expected the complete set of 18 dossiers")
    output = []
    times = {"rules": [], "priority": []}
    for entry in fixtures:
        task = Task.model_validate(entry["task"])
        allowed = {"BUYER", "SHOP"} if task.kind == "PRICE" else {"INTAKE"}
        reduced = task.model_copy(update={"sources": [s for s in task.sources if s.type in allowed]})
        training_sample = fingerprint(reduced) in PRACTICE
        if training_sample == ("04-" in entry["family"]):
            raise ValueError("Practice and trial material must be separate")
        row = dict(case=entry["family"], sources=len(task.sources))
        refs = None
        for i in range(repeats+1):
            for key in (("rules","priority") if i%2 else ("priority","rules")):
                current = task.model_copy(update={"mode": key})
                start = perf_counter_ns()
                result = analyze(current)
                elapsed = (perf_counter_ns()-start)/1e6
                if i:
                    times[key].append(elapsed)
                found = {s["id"] for s in result["citations"]}
                if refs is not None and found != refs:
                    raise AssertionError("Evidence set changed")
                refs = found
                if not i:
                    metrics = material_rank(result,set(entry["gold"]))
                    if (metrics["missing"] or not set(entry["required"]) <= found
                            or found & set(entry["foreign"])):
                        raise AssertionError(f"Missing or foreign citations for {entry['family']}")
                    if (key=="rules") != (result["plan"]["ranker"]=="rules"):
                        raise AssertionError("Ranking fallback")
                    row[key]=metrics
                    row["topic"]=result["topic"]
                    row["alerts"]=result["plan"]["alerts"]
        output.append(row)
    summary = {}
    for subset, codes in (("practice",{"01"}),("complex",{"02"}),("trial",{"04"})):
        sample = [r for r in output if r["case"][1:3] in codes]
        summary[subset] = {mode:dict(total_reads=sum(row[mode]["reads"] for row in sample),
            visible=sum(row[mode]["visible"] for row in sample),first=sum(row[mode]["first"] for row in sample))
            for mode in times}
    timings = {k: dict(n=len(v),p50=round(median(v),4),p90=round(sorted(v)[int(.9*(len(v)-1))],4))
               for k,v in times.items()}
    return dict(summary=summary, details=output, timings_ms=timings,
                topics=dict(Counter(row["topic"] for row in output)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=audit(json.loads(args.fixtures.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True,exist_ok=False)
    write_new(args.out,"workflow.json",result)
    print(result["summary"],result["timings_ms"])
