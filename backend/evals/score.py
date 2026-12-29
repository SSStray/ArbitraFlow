"""Deterministic per-family paired comparisons. A shuffle is not an independent sample."""
from collections import defaultdict
import math
from random import Random
from statistics import mean, median


def measure(case, groups):
    seen = set()
    first_complete = None
    for i, group in enumerate(groups, 1):
        seen.update(group.ids)
        if case.gold <= seen and first_complete is None:
            first_complete = i
    return dict(family=case.family, domain=case.task.kind, candidates=len(groups),
                reads=first_complete or len(groups)+1, top1=int(first_complete == 1),
                top3=int(bool(first_complete and first_complete <= 3)),
                missed=int(first_complete is None), wrong=int(bool(seen & case.foreign)))


def summarize(rows):
    return {domain: {k: round(mean(r[k] for r in rows if domain == "ALL" or r["domain"] == domain), 6)
                     for k in ("reads", "top1", "top3", "missed", "wrong")}
            for domain in ("ALL", "PRICE", "RETURN")}


def compare(before, after, seed=2719, iterations=5000):
    if not before or any((a["family"], a["candidates"]) != (b["family"], b["candidates"])
                         for a, b in zip(before, after, strict=True)):
        raise ValueError("Use identical cases and candidates")
    grouped = defaultdict(list)
    for a, b in zip(before, after):
        grouped[a["family"]].append(b["reads"]-a["reads"])
    deltas = [mean(values) for values in grouped.values()]
    rng = Random(seed)
    samples = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(iterations))
    wins = sum(d < 0 for d in deltas)
    losses = sum(d > 0 for d in deltas)
    n = wins + losses
    p = min(1., 2 * math.fsum(math.comb(n, i) for i in range(min(wins, losses)+1)) / 2**n)
    return dict(families=len(grouped), wins=wins, losses=losses, ties=len(grouped)-n,
                mean_delta=round(mean(deltas), 5), median_delta=median(deltas),
                ci95=[round(samples[int((iterations-1)*q)], 5) for q in (.025, .975)],
                sign_p_two_sided=float(f"{p:.9g}"))


def gate(current, proposed):
    reasons = []
    if proposed["ALL"]["reads"] >= current["ALL"]["reads"]:
        reasons.append("no_read_saving")
    for key in ("PRICE", "RETURN"):
        a, b = current[key], proposed[key]
        if b["wrong"] or b["missed"]:
            reasons.append(key+"_unsafe")
        if b["top1"] < a["top1"] or b["top3"] < a["top3"] or b["reads"] > a["reads"]:
            reasons.append(key+"_regression")
    return reasons
