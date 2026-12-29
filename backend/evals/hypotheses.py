"""Check reference scope and question-selection independence on synthetic practice packets."""
import argparse
from collections import Counter
import json
from pathlib import Path

from app.assist import Task
from app.deliberation import deliberate
from app.reasoning import compare


def run(task, select):
    buyer, merchant = "买家主张", "商家主张"
    refs = deliberate(task, buyer, merchant, select=None)["refs"]
    allowed = {uid for group in refs.values() for uid in group}
    docs = {s.id: s.body for s in task.sources if s.id in allowed}
    plan = compare(buyer, merchant, docs, task, refs, select=select)
    for field in ("buyer", "merchant", "gaps", "promoted"):
        if not set(plan[field]) <= docs.keys():
            raise ValueError("Reference outside the supplied packet")
    return plan["state"], plan["buyer"], plan["merchant"], plan["gaps"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets", nargs="+", type=Path)
    seen, states = set(), Counter()
    for path in parser.parse_args().packets:
        for item in json.loads(path.read_text(encoding="utf-8")):
            code = item["family"]
            if not code.startswith(("P01-", "R01-", "P02-", "R02-", "P03-", "R03-")):
                continue
            if code in seen:
                raise ValueError(f"Duplicate practice packet {code}")
            seen.add(code)
            task = Task.model_validate(item["task"])
            first = run(task, lambda _, options: next(iter(options)))
            last = run(task, lambda _, options: next(reversed(options)))
            if first != last:
                raise ValueError(f"Question selection changed the evidence for {code}")
            states[first[0]] += 1
            print(code, first[0])
    if not seen:
        raise ValueError("No practice packets supplied")
    print(json.dumps({"n": len(seen), "states": states}))


if __name__ == "__main__":
    main()
