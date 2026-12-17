"""Summarize local worker fixture receipts; never substitutes for live benchmarks.

Generate JSONL with ADBOT_EXECUTION_BENCHMARK_FILE while running
backend/tests/test_execution_intelligence_browser.py. Run identical fixtures on
each revision with assertions enabled. A receipt precedes the final assertions,
so the status rate alone cannot establish a verified completion. See AdBotGym
for grading that reconciles assertions with worker measurements.
"""
import argparse
from collections import Counter
import json
import math
import statistics
from pathlib import Path


def summarize(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("Empty worker run")
    for row in rows:
        if (not isinstance(row.get("variant"), str) or not row["variant"].strip()
                or type(row.get("seconds")) not in (float, int)
                or not math.isfinite(row["seconds"]) or row["seconds"] < 0
                or any(type(row.get(key)) is not int or row[key] < 0 for key in ("calls", "tokens", "steps"))):
            raise ValueError("Invalid worker measurement")
    times = sorted(row["seconds"] for row in rows)
    return {"samples": len(rows), "median_seconds": statistics.median(times),
            "p95_seconds_nearest_rank": times[max(0, math.ceil(.95 * len(times)) - 1)],
            "success_rate": sum(row["status"] == "completed" for row in rows) / len(rows),
            "median_estimated_tokens": statistics.median(row["tokens"] for row in rows),
            "median_calls": statistics.median(row["calls"] for row in rows),
            "median_steps": statistics.median(row["steps"] for row in rows),
            "total_calls": sum(row["calls"] for row in rows),
            "total_estimated_tokens": sum(row["tokens"] for row in rows),
            "tasks_per_execution_second": len(rows) / sum(times) if sum(times) else None,
            "variants": dict(Counter(row["variant"] for row in rows)), "raw_receipts": rows}


def compare(before, after):
    base, candidate = summarize(before), summarize(after)
    if base["variants"] != candidate["variants"]:
        raise ValueError("Worker runs must include equal sample counts for each variant")
    return {"environment": "local browser, fixture provider, estimated serialized tokens",
            "success_rate_definition": "reported completed status only, requires separate assertion checks",
            "before": base, "after": candidate}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after), indent=2, allow_nan=False))
