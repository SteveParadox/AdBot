"""Simulate limited pair admission on public, retired evidence. Do not score answers here."""
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
from random import Random
import re
import sys

from inputs import panels

SEED = 21473
FRACTIONS = (.25, .375, .5, .75)
ORDERINGS = ("observed", "overlap", "role", "not_contradicted", "contrast", "shortlist", "wide")
TRIALS = 32


def words(s):
    return {w.removesuffix("s") for w in re.findall(r"\w+", (s or "").lower())}


def score(item, role, strategy):
    if strategy == "observed":
        return 0
    if strategy == "overlap":
        return len(words(item["subject"]) & (words(item["description"]) | words(item.get("label"))))
    if strategy in ("shortlist", "wide"):
        strategy = "role"
    contradiction, support, _ = role
    return {"role": support, "not_contradicted": -contradiction,
            "contrast": support / max(contradiction, 1e-10)}[strategy]


def compare(data, observations):
    groups = defaultdict(list)
    for row in data:
        if observations[row["id"]].get("role"):
            groups[row["objective"]].append(row)
    total = sum(len(group) for group in groups.values())
    result = {"groups": len(groups), "assessments": total, "positive": sum(row["truth"] == "match"
              for group in groups.values() for row in group), "trials": TRIALS, "seed": SEED, "limits": []}
    for limit in FRACTIONS:
        for policy in ORDERINGS:
            rng = Random(SEED)
            sums = defaultdict(int)
            for group in groups.values():
                budget = max(6, ceil(limit * 6 * len(group)))
                upfront = len(group) if policy in ("role", "not_contradicted", "contrast") else 0
                if policy in ("shortlist", "wide"):
                    upfront = min(len(group), budget // (4 if policy == "shortlist" else 3))
                per_row = 5 if upfront else 6
                capacity = max(0, (budget - upfront) // per_row)
                for _ in range(TRIALS):
                    order = rng.sample(group, len(group))
                    if policy in ("shortlist", "wide"):
                        order.sort(key=lambda r: -score(r, None, "overlap"))
                        order[:upfront] = sorted(order[:upfront], key=lambda r: -score(
                            r, observations[r["id"]]["role"], policy))
                    else:
                        order.sort(key=lambda r: -score(r, observations[r["id"]]["role"], policy))
                    selected = order[:capacity]
                    sums["positive"] += sum(row["truth"] == "match" for row in selected)
                    sums["selected"] += len(selected)
                    sums["allowance"] += budget
                    sums["used"] += upfront + per_row * len(selected)
            result["limits"].append({"fraction": limit, "method": policy, "counts": dict(sums),
                                     "positive_reached": sums["positive"] / (TRIALS * result["positive"]),
                                     "assessment_reached": sums["selected"] / (TRIALS * total)})
    return result


if __name__ == "__main__":
    raw = json.loads(Path(sys.argv[1]).read_text())
    obs = {row["id"]: row for row in raw["records"]}
    print(json.dumps({panel: compare(data, obs) for panel, data in panels().items()}, indent=2))
