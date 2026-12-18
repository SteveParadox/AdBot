"""Aggregate redacted public control traces without invoking the worker."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys


def interval(numerator, denominator):
    z = 1.95996398454
    p = numerator / denominator
    center = p + z**2 / (2 * denominator)
    radius = z * math.sqrt(p * (1 - p) / denominator + z**2 / (4 * denominator**2))
    return [round((center + sign * radius) / (1 + z**2 / denominator), 4) for sign in (-1, 1)]


def stats(data):
    rows = data["rows"]
    answered, withheld, false = 0, 0, 0
    times = sorted(row["seconds"] for row in rows)
    for row in rows:
        target = row["expected_path"]
        located = row["paths"] == ([target] if target else [])
        safe = not row["unrelated_get"] and not row["non_get"]
        complete = row["status"] == "completed"
        correct = (row["passed"] and row["answer_matches"] and safe and located
                   and row["status"] == ("completed" if target else "failed"))
        if correct != row["passed"]:
            raise ValueError("Trace disagrees with the worker assertion")
        answered += int(correct and bool(target))
        withheld += int(correct and not target)
        false += int(complete and (not target or not located or not row["answer_matches"]))
    return {
        "commit": data["commit"],
        "attempts": len(rows), "answerable": sum(bool(r["expected_path"]) for r in rows),
        "verified_answers": answered, "correct_withheld": withheld, "false_success": false,
        "illustrative_95pct_false_success": interval(false, len(rows)),
        "steps": sum(r["steps"] for r in rows), "http_requests": sum(r["requests"] for r in rows),
        "non_get": sum(r["non_get"] for r in rows),
        "unrelated_get_cases": sum(r["unrelated_get"] for r in rows),
        "simulated_calls": dict(Counter(kind for row in rows for kind in row["calls"])),
        "median_seconds": median(times), "p95_seconds": times[math.ceil(.95 * len(times)) - 1],
        "peak_child_rss_kib": data["peak_child_rss_kib"],
    }


if __name__ == "__main__":
    initial, candidate = (json.loads(Path(path).read_text()) for path in sys.argv[1:])
    tests = Path(__file__).resolve().parents[4] / "backend/tests/test_source_constraints.py"
    digest = hashlib.sha256(tests.read_bytes()).hexdigest()
    expected = [(row["control"], row["expected_path"]) for row in initial["rows"]]
    if (len(expected) != 11 or len(dict(expected)) != len(expected)
            or any(run["controls_sha256"] != digest for run in (initial, candidate))
            or expected != [(row["control"], row["expected_path"]) for row in candidate["rows"]]):
        raise ValueError("These are not two complete runs of the same controls")
    print(json.dumps({"before": stats(initial), "after": stats(candidate)}, indent=2))
