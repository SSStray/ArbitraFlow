"""Compare competing explanations using this file only. Prior reviews rank questions, never facts."""
from pathlib import Path
from math import log
import json
import re

from app.evidence import candidates as evidence_groups, price_scope
from app.inquiry import words
from app.investigator import LOCK, LOG, MODEL, choose

GUIDES = json.loads(Path(__file__).with_name("review_guides.json").read_text(encoding="utf-8"))
# Natural-language questions add accidental matches such as "的是" to unrelated topics.
INDEX = {g["id"]: words(g["tags"]) | words(g["title"]) for g in GUIDES}
IDF = {w: log(1 + len(INDEX) / sum(w in terms for terms in INDEX.values()))
       for terms in INDEX.values() for w in terms}


def retrieve(kind, query, historical, signals):
    """IDF-weighted Chinese bigrams. A historical match may re-rank, not create a hit."""
    terms = words(query)
    past = words(historical)

    def weight(g):
        shared = INDEX[g["id"]] & terms
        score = sum(IDF[t] * (1.4 if t in past else 1) for t in sorted(shared))
        return score + (50 if g["id"] in signals else 0)

    eligible = [g for g in GUIDES if g["kind"] == kind and weight(g) > 0]
    ranked = sorted(eligible, key=weight, reverse=True)
    if not ranked:
        ranked = [GUIDES[-1]]
    return [{k: v for k, v in g.items() if k not in {"tags", "kind"}} for g in ranked[:3]]


def precedent(history, docs, task):
    """Reuse a reviewed question only if a complete current group matches the original group."""
    if not history or task is None:
        return "", "", []
    groups = [g.ids for g in evidence_groups(task) if len(g.rows) <= 5 and set(g.ids) <= docs.keys()]
    terms = {key: words(body) for key, body in docs.items()}
    best = None
    for item in history:
        original = [words(row) for row in item.rows]
        if not original or any(len(row) < 3 for row in original):
            continue
        for ids in groups:
            if len(ids) != len(original):
                continue
            overlaps = [len(row & terms[uid]) / len(row | terms[uid]) for row, uid in zip(original, ids)]
            score = sum(overlaps) / len(overlaps)
            if min(overlaps) >= .55 and (best is None or score > best[0]):
                best = score, item, ids
    return (best[1].id, best[1].query, best[2]) if best else ("", "", [])


def facts(task, refs, docs):
    """Return leads for each account, explicit uncertainty, and the most material issues."""
    def ids(*fields):
        return list(dict.fromkeys(i for f in fields for i in refs.get(f, [])))[:6]

    if task.kind == "PRICE":
        scope = price_scope((s for s in task.sources if s.id in ids("exchange")), task.line)
        if scope == "CONFLICT":
            return ids("exchange"), ids("other", "exchange"), ids("exchange"), "CONFLICT", {"P-CHANGE"}
        if scope == "BUYER_LEAD":
            return ids("exchange"), ids("refund", "policy"), [], "BUYER_LEAD", {"P-SCOPE", "P-LEDGER"}
        if scope == "MERCHANT_LEAD":
            return ids("cart"), ids("exchange", "policy"), [], "MERCHANT_LEAD", {"P-SCOPE"}
        issue = {"P-SCOPE-LOG", "P-SCOPE"} if "registration" in refs else {"P-SCOPE"}
        return (ids("exchange", "cart"), ids("other", "refund", "policy"),
                ids("scope", "proof", "registration", "exchange"), "GAP", issue)

    if "reversal" in refs:
        return ids("parcel"), ids("normal", "reversal"), ids("reversal", "intake"), "CONFLICT", {"R-SCAN"}
    if "trace" in refs:
        return ids("trace", "parcel"), ids("normal"), ids("gap"), "BUYER_LEAD", {"R-SCAN"}
    continuous = any("连续" in docs[i] and "未见" in docs[i] and "不连续" not in docs[i]
                     for i in ids("intake"))
    if continuous and "gap" not in refs:
        return ids("parcel", "proof"), ids("intake", "normal"), ids("weight"), "MERCHANT_LEAD", {"R-LINK"}
    return (ids("parcel", "proof"), ids("normal", "refund"), ids("gap", "weight", "intake"),
            "GAP", {"R-LINK", "R-SCAN"})


def similar(text, docs):
    terms = words(text)
    scores = {uid: len(terms & words(body)) for uid, body in docs.items()}
    return [uid for uid in sorted(scores, key=scores.get, reverse=True) if scores[uid]][:3]


def pick(buyer, merchant, docs, guides, prior, select):
    if len(guides) == 1:
        return 0, "RETRIEVAL"
    if (select is choose and not MODEL.is_file()) or not LOCK.acquire(timeout=1):
        return 0, "RETRIEVAL"
    try:
        prompt = ("选择最能区分买家说法、商家说法和现有材料不足三种解释的查证问题。"
                  "只选可对照原始记录的问题，不判责。\n买家：" + buyer[:100] + "\n商家：" + merchant[:100])
        if prior:
            prompt += "\n专员以前优先核对的问题，仅供参考：" + prior
        prompt += "\n当前原文：" + "\n".join(d[:75] for d in list(docs.values())[:4])
        options = {g["id"]: g["question"] for g in guides}
        selected = select(prompt, options)
        if selected in options:
            return list(options).index(selected), "MODEL"
    except Exception:
        LOG.exception("Unable to select a check")
    finally:
        LOCK.release()
    return 0, "RETRIEVAL"


def compare(buyer, merchant, docs, task=None, refs=None, history=(), select=choose):
    """Branch predictions come from the retrieved guide. Do not use overlap as a truth score."""
    if task is not None:
        left, right, gaps, state, signals = facts(task, refs, docs)
        kind = task.kind
    else:
        # No typed provenance on free text. Only point to related rows, never infer corroboration.
        left, right = similar(buyer, docs), similar(merchant, docs)
        gaps = [k for k, v in docs.items() if re.search("未|缺|无法|空白|没有|不清|截断|待核", v)]
        state, signals, kind = "UNVERIFIED", set(), "ANY"
    prior_id, hint, promoted = precedent(history, docs, task)
    ordered = list(dict.fromkeys(promoted + gaps + left + right + list(docs)))
    query = "\n".join([buyer, merchant, *(docs[i] for i in ordered[:8])])
    guides = retrieve(kind, query, hint, signals)
    # An already identified gap or retraction must not be displaced by a weaker lexical match.
    candidates = [g for g in guides if g["id"] in signals] or guides
    selected, via = pick(buyer, merchant, {i: docs[i] for i in ordered}, candidates, hint, select)
    guides.insert(0, guides.pop(guides.index(candidates[selected])))
    return dict(state=state, via=via, guides=guides, buyer=left, merchant=right,
                gaps=gaps, history=prior_id, promoted=promoted)


def context_for(plan, history=()):
    guide = plan["guides"][0]
    context = guide["rule"] + " " + guide["question"]
    for entry in history:
        if entry.id == plan["history"]:
            context += " 类案核对问题：" + entry.query
    return context
