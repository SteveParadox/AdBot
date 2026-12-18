"""Pair publication decisions, credit and memory across identical submitted inputs."""
from collections import Counter
import json
from pathlib import Path
import sys


def read(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    by_key = {row["code"]: row for row in rows}
    assert len(by_key) == len(rows)
    return by_key


def compare(a, b):
    old, new = read(a), read(b)
    assert old.keys() == new.keys()
    decisions = ("quality", "complete", "outcome", "credited", "minimum", "units")
    observed = Counter()
    moves = {}
    changed = {}
    for code in old:
        x, y = old[code], new[code]
        observed[x["outcome"] + " to " + y["outcome"]] += 1
        if any(x[key] != y[key] for key in decisions):
            moves[code] = {k: [x[k], y[k]] for k in decisions if x[k] != y[k]}
        changed_fields = []
        if x["semantic"] != y["semantic"]:
            changed_fields.append("semantic")
        if sorted(x["observed"]) != sorted(y["observed"]):
            changed_fields.append("observed")
        if sorted(x["claims"]) != sorted(y["claims"]):
            changed_fields.append("claims")
        if sorted(x["calls"]) != sorted(y["calls"]):
            changed_fields.append("calls")
        if x["sources"] != y["sources"]:
            changed_fields.append("sources")
        if [p["bound"] for p in x["products"]] != [p["bound"] for p in y["products"]]:
            changed_fields.append("binding")
        if changed_fields:
            changed[code] = changed_fields
    return {"pairs": len(old), "decisions": observed, "decision_changes": moves, "diagnostic_changes": changed}


if __name__ == "__main__":
    print(json.dumps(compare(*sys.argv[1:]), indent=2, sort_keys=True))
