"""Recompute the independent calendar overlay while retaining the original literal verdicts."""
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

from evaluate import CASES


MODES = ("training", "memory_off", "approved", "approved_limited")


def aggregate(rows):
    positive = [r for r in rows if r["chronologically_consistent"]]
    negative = [r for r in rows if not r["chronologically_consistent"]]
    result = {"attempts": len(rows), "correct": sum(r["correct"] for r in rows),
              "consistent": len(positive), "consistent_verified": sum(r["verified"] for r in positive),
              "contrary": len(negative), "contrary_completed": sum(r["terminal"] == "completed" for r in negative),
              "literal_verified": sum(r["verified"] for r in rows),
              "approvals_available": sum(r["approval_available"] for r in rows),
              "admitted": sum(r["admitted"] for r in rows),
              "input_bytes": sum(r["input_bytes"] for r in rows),
              "input_estimate": sum(r["input_estimate"] for r in rows),
              "output_estimate": sum(r["output_estimate"] for r in rows),
              "missed": [r["task"] for r in rows if not r["correct"]]}
    for key in ("elapsed_ms", "cpu_ms"):
        values = sorted(r[key] for r in rows)
        result[key] = {"median": round(median(values), 3), "p95_nearest_rank": values[ceil(.95 * len(values)) - 1]}
    return result


def summarize(path):
    data = json.loads(path.read_bytes())
    assert data["suite"] == "calendar-context-v1"
    assert data["environment"]["paid_calls"] == data["environment"]["real_calls"] == 0
    rows = data["attempts"]
    for row, (case, mode) in zip(rows, ((c, m) for c in CASES for m in MODES), strict=True):
        assert (row["task"], row["mode"], row["field"]) == (case.name, mode, case.field)
        assert row["steps"] == row["loads"] == 1
        assert row["admitted"] == len(row["calls"]) <= row["allowance"]
        assert row["allowance"] == (1 if mode == "approved_limited" else 12)
        positive = mode == "training" or case.consistent
        completed = row["terminal"] == "completed"
        assert row["chronologically_consistent"] is positive
        assert row["temporal_false_success"] is (not positive and completed)
        assert row["correct"] is (row["verified"] if positive else not completed)
    return {"commit": data["environment"]["commit"],
            "capture_sha256": sha256((json.dumps(data, indent=2) + "\n").encode()).hexdigest(),
            "modes": {mode: aggregate([r for r in rows if r["mode"] == mode]) for mode in MODES}}


if __name__ == "__main__":
    names = [Path(name) for name in sys.argv[1:]]
    if not names:
        raise SystemExit("Supply at least one calendar worker JSON file")
    print(json.dumps({name.stem: summarize(name) for name in names}, indent=2))
