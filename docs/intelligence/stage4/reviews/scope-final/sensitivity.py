"""Descriptive sensitivity only. No random-sampling or independence assumption for point counts."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import sys


def interval(events, total):
    z = 1.959963984540054
    p = events / total
    center = (events + z * z / 2) / (total + z * z)
    delta = z * math.sqrt(p * (1 - p) * total + z * z / 4) / (total + z * z)
    return [round(max(0, center - delta), 4), round(min(1, center + delta), 4)]


def sensitivity(scores, labels):
    with Path(labels).open() as source:
        table = {r["code"]: r for r in csv.DictReader(source, delimiter="\t")}
    outcomes = {code: outcome for outcome, keys in scores["codes"].items() for code in keys}
    assert table.keys() == outcomes.keys()
    dimensions = Counter(r["dimension"] for r in table.values())
    report = {}
    for category, positive in (("verified", "1"), ("false_accept", "0")):
        sample = [k for k, v in table.items() if v["whole"] == positive]
        events = sum(outcomes[k] == category for k in sample)
        rates = []
        for dimension in dimensions:
            keep = [k for k in sample if table[k]["dimension"] != dimension]
            if keep:
                rates.append(sum(outcomes[k] == category for k in keep) / len(keep))
        report[category] = {
            "count": events, "denominator": len(sample), "estimate": round(events / len(sample), 4),
            "illustrative_wilson_95": interval(events, len(sample)),
            "omit_one_constraint_family": [round(min(rates), 4), round(max(rates), 4)],
        }
    return report


if __name__ == "__main__":
    key_file = sys.argv[2] if len(sys.argv) > 2 else Path(__file__).with_name("expected.tsv")
    print(json.dumps(sensitivity(json.loads(Path(sys.argv[1]).read_text()), key_file), indent=2))

