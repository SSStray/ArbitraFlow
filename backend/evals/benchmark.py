"""Compare a frozen candidate with rules and optional local Qwen. Never fit on this set."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median, mean
from time import perf_counter_ns

from app import investigator
from app.ranking import parse_policy
from evals.rsi import prepare, write_new
from evals.score import summarize, measure, compare, gate


def pick(task, groups):
    question = ("哪组问答最能直接说明这款商品保价是否覆盖平台券后的差额？不要选退款进度或操作方法。"
                if task.kind == "PRICE" else
                "哪组记录最能核实本包裹实际开出的件数或录像是否可关联？不要选任务流转通知。")
    options = {i: g.text for i, g in enumerate(groups)}
    if not 1 <= len(options) <= 6:
        raise ValueError("Qwen option count out of range")
    best = investigator.choose(question, options)
    return [groups[best]] + [g for i, g in enumerate(groups) if i != best]


def is_clean(a, b):
    # IDs, price, SKU and timestamps cannot make repeated wording independent.
    def phrases(cases):
        from app.ranking import CJK
        return {tuple(CJK.findall(s.body)) for c in cases for s in c.task.sources
                if s.type in ("BUYER", "SHOP", "INTAKE") and s.id not in c.foreign}
    return not phrases(a).intersection(phrases(b))


def stats(rows):
    times = sorted(r["ms"] for r in rows)
    return dict(scores=summarize(rows), fallbacks=sum(r["fallback"] for r in rows),
                p50_ms=round(median(times), 5), p90_ms=times[int(.9*(len(times)-1))],
                mean_chars=round(mean(r["chars"] for r in rows), 2))


def run(cases, policy, qwen):
    data = prepare(cases)
    records = {name: [] for name in ["input", "rules", "learned"] + (["qwen"] if qwen else [])}
    if qwen:
        if not investigator.MODEL.is_file():
            raise FileNotFoundError("No Qwen model, omit --qwen for the paired CPU experiment")
        investigator.load_model()
    for i, (case, base) in enumerate(data):
        order = {s.id:j for j,s in enumerate(case.task.sources)}
        # Same set for all four rankers. Input order is not an estimated human search.
        for mode, rows in records.items():
            fallback = False
            start = perf_counter_ns()
            if mode == "input":
                groups = sorted(base, key=lambda g: order[g.rows[0].id])
            elif mode == "rules":
                groups = base
            elif mode == "learned":
                groups = policy.rank(case.task.kind, base)
            else:
                try:
                    groups = pick(case.task, base)
                except (ValueError, IndexError, KeyError, RuntimeError):
                    fallback, groups = True, base
            elapsed = (perf_counter_ns()-start) / 1e6
            row = measure(case, groups)
            row.update(ms=round(elapsed, 6), fallback=fallback,
                       chars=sum(len(g.text) for g in groups[:row["reads"]]))
            rows.append(row)
        if qwen and (i+1)%32 == 0:
            print("ranked", i+1, "/", len(data), flush=True)
    summary = {mode: stats(rows) for mode, rows in records.items()}
    tests = {}
    for key in ["ALL", "PRICE", "RETURN"]:
        pairs = [[row for row in records[mode] if key in ("ALL",row["domain"])]
                 for mode in ["rules", "learned"]]
        tests[key] = compare(*pairs)
    reasons = gate(summary["rules"]["scores"], summary["learned"]["scores"])
    if tests["ALL"]["ci95"][1] >= 0:
        reasons.append("uncertain_read_saving")
    return dict(summary=summary, paired=tests, release_blockers=reasons, cases=len(data),
                repeats=len(data)//tests["ALL"]["families"]), records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--qwen", action="store_true")
    args = parser.parse_args()
    from evals.scenes import fit, validation
    from evals.unseen import final
    blob = args.policy.read_bytes()
    policy = parse_policy(json.loads(blob))
    cases = final()
    if not is_clean(cases, fit()+validation()):
        raise ValueError("Repeated final-set wording")
    args.out.mkdir(parents=True, exist_ok=False)
    summary, raw = run(cases, policy, args.qwen)
    summary.update(version=policy.name, file_sha256=sha256(blob).hexdigest())
    write_new(args.out, "benchmark.json", summary)
    write_new(args.out, "observations.json", raw)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
