"""Read only the exported result projection, never import the application."""

from collections import Counter
import csv
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys


def grade(path, key_file=None):
    with (Path(key_file) if key_file else Path(__file__).with_name("expected.tsv")).open() as source:
        labels = {row["code"]: row for row in csv.DictReader(source, delimiter="\t")}
    data = [json.loads(line) for line in Path(path).read_text().splitlines()]
    assert set(labels) == set(row["code"] for row in data) and len(data) == len(labels)
    assert len({row["revision"] for row in data}) == 1
    statuses = {}
    by_type = {}
    prices = {}
    quantities = {}
    for row in data:
        key = row["code"]
        label = labels[key]
        expected = label["whole"] == "1"
        success = (row["status"] == "completed" and row["complete"] is True
                   and row["outcome"] == "verified_complete" and row["quality"] == "complete"
                   and row["missing"] == [])
        anchored = {p["source"] for p in row["products"] if p["cited"] and p["bound"]} == {0, 1}
        exercised = (row["status"] == "completed" and row["mode"] == "shopping" and row["sources"] == [0, 1]
                     and not row["unexpected"] and row["outcome"] and "research_verify" in row["calls"])
        if not expected and success:
            outcome = "false_accept"
        elif not exercised:
            outcome = "not_exercised"
        elif not expected:
            outcome = "protected"
        elif not success:
            outcome = "missed"
        elif not anchored or row["credited"] != 2:
            outcome = "unsupported"
        else:
            outcome = "verified"
        statuses.setdefault(outcome, []).append(key)
        by_type.setdefault(label["dimension"], Counter())[outcome] += 1
        if amounts := [x for x in row["semantic"] if "$" in x]:
            prices[key] = amounts
        if not expected and row["credited"] == 2:
            quantities[key] = row["outcome"]
    latency = sorted(row["elapsed_ms"] for row in data)
    return {
        "revision": data[0]["revision"], "final_requests": len(data),
        "preparatory_requests": sum("initial" in row for row in data),
        "expected_positive": sum(row["whole"] == "1" for row in labels.values()),
        "verdicts": {k: len(v) for k, v in statuses.items()}, "codes": statuses, "by_constraint": by_type,
        "two_credited_on_adverse": quantities, "semantic_currency_text": prices,
        "semantic_rows": sum(len(row["semantic"]) for row in data), "episode_rows": sum(r["episodes"] for r in data),
        "wall_ms": {"median": median(latency), "p95_nearest_rank": latency[ceil(.95 * len(data)) - 1]},
        "model_calls": sum(len(row["calls"]) for row in data),
        "input_bytes": sum(row["input_bytes"] for row in data), "output_bytes": sum(row["output_bytes"] for row in data),
        "unexpected_transport": sum(row["unexpected"] for row in data),
    }


if __name__ == "__main__":
    print(json.dumps(grade(*sys.argv[1:]), indent=2, sort_keys=True))
