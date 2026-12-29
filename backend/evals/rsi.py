"""Offline, bounded recursive improvement of evidence order. Never changes the serving policy."""
import argparse
from collections import Counter
from dataclasses import asdict, replace
import json
import math
from pathlib import Path

from app.evidence import candidates
from app.ranking import Policy, VERSION, features, parse_policy, deployed
from evals.feedback import load_reviewed
from evals.scenes import fit, validation
from evals.score import gate, measure, summarize


def evaluate(dataset, policy):
    return [measure(case, policy.rank(case.task.kind, groups) if policy else groups)
            for case, groups in dataset]


def prepare(cases):
    return [(case, candidates(case.task)) for case in cases]


def train(dataset, parent, width, scale, hard):
    weights = {}
    for kind in ("PRICE", "RETURN"):
        # Unique words supported by at least two independent documents.
        pairs, documents = [], {}
        for case, groups in dataset:
            if case.task.kind != kind:
                continue
            truth = [g for g in groups if case.gold <= set(g.ids)]
            if len(truth) != 1 or case.foreign.intersection(uid for g in groups for uid in g.ids):
                raise ValueError(f"Fix retrieval before optimization: {case.family}")
            pos = truth[0]
            for group in groups:
                documents[group.text] = features(group, width)
            a = documents[pos.text]
            for other in groups:
                if other is pos:
                    continue
                b = documents[other.text]
                pairs.append((a-b, b-a, pos.baseline - other.baseline, case.family))
        support = Counter(word for tokens in {frozenset(t) for t in documents.values()} for word in tokens)
        # Warm start from the last accepted policy, never the rejected trial.
        params = {w: parent.weights[kind].get(w, 0.) if parent else 0.
                  for w, n in sorted(support.items()) if n >= 2}
        samples = [(tuple(sorted(l & params.keys())), tuple(sorted(r & params.keys())), margin,
                    3 if family in hard else 1) for l, r, margin, family in pairs]
        for epoch in range(10):
            rate = .045 / (1 + epoch * .25)
            for left, right, margin, weight in samples:
                value = sum(params[w] for w in left) - sum(params[w] for w in right)
                gradient = rate * weight / (1 + math.exp(min(40, margin + scale * value)))
                for w in left:
                    params[w] += gradient
                for w in right:
                    params[w] -= gradient
            params = {w: v*.96 for w, v in params.items()}
        weights[kind] = {w: round(v, 5) for w, v in params.items() if abs(v) >= .005}
    return parse_policy(asdict(Policy(VERSION, width, scale, weights)))


def improve(training, selection, rounds=4, *, parent=None, reviewed=()):
    if not 1 <= rounds <= 4:
        raise ValueError("Expected one to four rounds")
    if {c.family for c, _ in training} & {c.family for c, _ in selection}:
        raise ValueError("Training and selection families overlap")
    champion = parent
    history = []
    current = summarize(evaluate(selection, parent))
    previous = parent.name if parent else "rules"
    initial = evaluate(reviewed, parent)
    # Hold out entire wording families for error mining. Otherwise a small vocabulary
    # memorizes the training sentences and terminates the loop prematurely.
    folds = [[(c, gs) for c, gs in training if int(c.family[-2:]) % 4 == k] for k in range(4)]
    fold_parents = [None] * len(folds)
    for i in range(1, rounds+1):
        errors = [r for fold, model in zip(folds, fold_parents)
                  for r in evaluate(fold, model) if not r["top1"]]
        hard = {r["family"] for r in errors}
        hard.update(r["family"] for r in evaluate(reviewed, champion) if not r["top1"])
        if not hard:
            break
        domain_errors = Counter(row["domain"] for row in errors)
        # Failed families determine loss emphasis. Broaden context only in later rounds.
        width = min(i + (parent.width - 1 if parent else 0), 3)
        trials = []
        for scale in (.5, 1., 2., 4.):
            model = train(training, champion, width, scale, hard)
            scores = summarize(evaluate(selection, model))
            reasons = gate(current, scores)
            feedback = evaluate(reviewed, model)
            if any(new["reads"] > old["reads"] for old, new in zip(initial, feedback, strict=True)):
                reasons.append("review_regression")
            if feedback and not any(new["reads"] < old["reads"] for old, new in zip(initial, feedback, strict=True)):
                reasons.append("no_review_improvement")
            trials.append((model, scores, reasons, [r["reads"] for r in feedback]))
        accepted = [t for t in trials if not t[2]]
        best = min(accepted, key=lambda t:(t[1]["ALL"]["reads"], -t[1]["ALL"]["top1"],
                                            t[0].scale), default=None)
        history.append(dict(round=i, parent=previous, training_error_families=sorted(hard),
                            training_misses=dict(domain_errors), before=current, width=width,
                            candidates=[dict(scale=t[0].scale, result=t[1], rejected=t[2],
                                             **({"review_reads": t[3]} if reviewed else {})) for t in trials],
                            picked=best[0].scale if best else None))
        if best is None:
            break
        champion, current = best[:2]
        initial = evaluate(reviewed, champion)
        for k, fold in enumerate(folds):
            subset = [case for part in folds if part is not fold for case in part]
            fold_parents[k] = train(subset, fold_parents[k], width, champion.scale, hard)
        previous = f"round-{i}"
    if parent and champion is not parent:
        champion = replace(champion, name="af-rank-" + str(int(parent.name.split("-")[-1])+1))
    return champion, history


def write_new(folder, name, data):
    with (folder/name).open("x", encoding="utf-8", newline="\n") as output:
        json.dump(data, output, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New run directory outside the serving package")
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--feedback", type=Path, help="Approved local practice samples. Compare against serving version.")
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]/"app"):
        parser.error("Offline jobs cannot publish to app")
    examples = load_reviewed(args.feedback) if args.feedback else []
    parent = deployed() if examples else None
    if examples and not parent:
        parser.error("The pinned parent is unavailable")
    args.out.mkdir(parents=True, exist_ok=False)
    training, selection = prepare(fit()+examples), prepare(validation())
    reviewed = prepare(examples)
    model, history = improve(training, selection, args.rounds, parent=parent, reviewed=reviewed)
    audit = dict(train=len(training), selection=len(selection), history=history,
                 selection_base=summarize(evaluate(selection, parent)),
                 selection_end=summarize(evaluate(selection, model)), publish=False)
    if examples:
        audit.update(parent=parent.name, approved_examples=len(examples),
                     before=[r["reads"] for r in evaluate(reviewed, parent)],
                     after=[r["reads"] for r in evaluate(reviewed, model)], rejected=model is parent)
    write_new(args.out, "selection.json", audit)
    if model and model is not parent:
        write_new(args.out, "candidate.json", asdict(model))
    print(json.dumps({k:v for k,v in audit.items() if k != "history"}))
    for row in history:
        print(row["round"], row["training_misses"], "picked", row["picked"],
              [(t["scale"],t["result"]["ALL"]["reads"],t["rejected"]) for t in row["candidates"]])
    print("Offline candidate only. No production changes.")


if __name__ == "__main__":
    main()
