"""Read V4 trial CSV locally. No raw text, scoring keys or live services."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import mean, median

from evals.score import compare


BOOLEANS = ("interrupted","resumed","matched","finalMatched","keyEvidence","firstUseful")
NUMBERS = ("round","elapsedMs","activeMs","firstMs","requests","redundant","failed","reports",
           "modelCalls","lookups","semanticHits","abstained","viewed","adopted")
FIELDS = ("participant","scenario","arm","ranker",*BOOLEANS,*NUMBERS)


def load(path: Path):
    with path.open(encoding="utf-8-sig",newline="") as source:
        reader=csv.DictReader(source)
        columns=reader.fieldnames or []
        if not set(FIELDS) <= set(columns) or len(columns)!=len(set(columns)):
            raise ValueError("Expected a V4 trial CSV")
        for index,record in enumerate(reader,2):
            row={k:record[k] for k in FIELDS}
            if (not all(row[k] in ("true","false") for k in BOOLEANS)
                    or not all((row[k] or "").isdecimal() for k in NUMBERS)
                    or row["arm"] not in ("A","B","C") or not all(row[k] for k in ("participant","scenario","ranker"))):
                raise ValueError(f"Invalid record on line {index}")
            row.update({k:row[k]=="true" for k in BOOLEANS})
            row.update({k:int(row[k]) for k in NUMBERS})
            if (row["round"]<1 or row["firstMs"]>row["elapsedMs"] or row["activeMs"]>row["elapsedMs"]
                    or row["redundant"]>row["requests"] or (row["firstUseful"] and not row["requests"])
                    or row["semanticHits"]+row["abstained"]>row["lookups"] or row["semanticHits"]>row["modelCalls"]
                    or max(row["modelCalls"],row["lookups"])>row["reports"]
                    or (row["arm"]=="A" and row["reports"]) or (row["arm"]!="C" and row["modelCalls"])):
                raise ValueError(f"Inconsistent values on line {index}")
            yield row


def rates(rows):
    if not rows:
        return {"n":0}
    durations=sorted(s["activeMs"] for s in rows)
    # Same linear interpolation as the experiment panel, including for n=1.
    left,frac=divmod(9*(len(durations)-1),10)
    p90=durations[left] if not frac else (durations[left]*(10-frac)+durations[left+1]*frac)/10
    asked=[s for s in rows if s["requests"]]
    return dict(n=len(rows),median_active_ms=median(durations),p90_active_ms=p90,
                median_first_ms=median(s["firstMs"] for s in rows),
                median_wall_ms=median(s["elapsedMs"] for s in rows),
                **{k:round(mean(float(s[k]) for s in rows),4) for k in
                   ("matched","finalMatched","keyEvidence","requests","redundant")},
                asked=len(asked),first_useful_rate=round(mean(s["firstUseful"] for s in asked),4) if asked else None,
                with_report=sum(s["reports"]>0 for s in rows),
                viewed=sum(s["viewed"]>0 for s in rows),adopted=sum(s["adopted"]>0 for s in rows),
                with_failure=sum(s["failed"]>0 for s in rows),
                with_qwen=sum(s["modelCalls"]>0 for s in rows),
                lookups=sum(s["lookups"] for s in rows),semantic_suggestions=sum(s["semanticHits"] for s in rows),
                unrouted=sum(s["abstained"] for s in rows),
                with_ranker=sum(s["ranker"].startswith("af-rank-") for s in rows))


def summarize(rows):
    groups=defaultdict(dict)
    excluded=Counter()
    intake={k:dict(submitted=0,skipped=0,resumed=0,unpaired=0) for k in "ABC"}
    for s in rows:
        key=s["round"],s["scenario"]
        if s["arm"] in groups[key] or any(x["participant"]==s["participant"] for x in groups[key].values()):
            raise ValueError("Duplicate participant or arm within a case")
        groups[key][s["arm"]]=s
        counts=intake[s["arm"]]
        counts["submitted"]+=1
        counts["skipped"]+=s["interrupted"]
        counts["resumed"]+=s["resumed"]
        if s["interrupted"] or s["resumed"]:
            excluded[s["arm"]]+=1
    complete=[g for g in groups.values() if len(g)==3 and all(not s["interrupted"] and not s["resumed"]
                                                              for s in g.values())]
    arms={k:rates([g[k] for g in complete]) for k in "ABC"}
    for k in "ABC":
        intake[k]["unpaired"]=intake[k]["submitted"]-excluded[k]-arms[k]["n"]

    def strata(field):
        keys=sorted({r[field] for g in complete for r in g.values()})
        return {p:{k:rates([g[k] for g in complete if g[k][field]==p]) for k in "ABC"} for p in keys}

    def durations(arm):
        return [dict(family=g[arm]["scenario"],candidates=3,reads=g[arm]["activeMs"]) for g in complete]

    pairs={}
    if complete:
        for left,right in ("AB","BC","AC"):
            difference=compare(durations(left),durations(right))
            # Six fixed scenarios and three demo seats do not justify population-level inference.
            difference.pop("sign_p_two_sided")
            pairs[right+"_minus_"+left+"_ms"]=difference
    return dict(protocol="TRIAL4",complete_triples=len(complete),excluded_or_pending=len(groups)-len(complete),
                submitted_by_arm=intake,interrupted_or_resumed_by_arm=dict(excluded),assigned_arms=arms,
                by_seat=strata("participant"),by_scenario=strata("scenario"),
                paired=pairs,unit="scenario; repeated rounds averaged; lower time is better",
                limitations="Descriptive pilot only. No inference about human savings, skill or production quality.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    args=parser.parse_args()
    print(json.dumps(summarize(load(args.file)),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
