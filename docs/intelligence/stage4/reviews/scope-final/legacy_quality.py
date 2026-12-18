"""Separate dashboard-quality comparison. It cannot confer verification on historical results."""
import csv
import json
from pathlib import Path
from statistics import median
import sys


def summarize(path):
    with Path(__file__).with_name("expected.tsv").open() as file:
        expected = {row["code"]: row["whole"] == "1" for row in csv.DictReader(file, delimiter="\t")}
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    assert {row["code"] for row in rows} == set(expected) and len(rows) == len(expected)
    assert len({row["revision"] for row in rows}) == 1
    values = {"adequate_marked_complete": [], "adverse_marked_complete": [],
              "adequate_marked_partial": [], "adverse_marked_partial": [], "unresolved": []}
    for row in rows:
        key = row["code"]
        if (row["status"] != "completed" or row["quality"] not in ("complete", "partial")
                or row["mode"] != "shopping" or row["sources"] != [0, 1]
                or row["unexpected"] or "research_verify" not in row["calls"]):
            values["unresolved"].append(key)
            continue
        group = "adequate" if expected[key] else "adverse"
        values[group + "_marked_" + row["quality"]].append(key)
    return {
        "revision": rows[0]["revision"], "quality_only": True,
        "worker_verification_receipts": sum(row["outcome"] is not None for row in rows),
        "counts": {k: len(v) for k, v in values.items()}, "codes": values,
        "calls": sum(len(row["calls"]) for row in rows),
        "input_bytes": sum(row["input_bytes"] for row in rows),
        "output_bytes": sum(row["output_bytes"] for row in rows),
        "median_ms": median(row["elapsed_ms"] for row in rows),
        "price_text_in_semantic_memory": [row["code"] for row in rows if any("$" in v for v in row["semantic"])],
    }


if __name__ == "__main__":
    print(json.dumps(summarize(sys.argv[1]), indent=2, sort_keys=True))
