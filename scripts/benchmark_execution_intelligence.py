"""Summarize local worker fixture receipts; never substitutes for live benchmarks.

Generate JSONL with ADBOT_EXECUTION_BENCHMARK_FILE while running
backend/tests/test_execution_intelligence_browser.py. Run identical fixtures on
the base commit with ADBOT_EXECUTION_BASELINE=1 before comparing receipts.
"""
import argparse
import json
import math
import statistics
from pathlib import Path


def summarize(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    times = sorted(row["seconds"] for row in rows)
    return {"samples": len(rows), "median_seconds": statistics.median(times),
            "p95_seconds_nearest_rank": times[max(0, math.ceil(.95 * len(times)) - 1)],
            "success_rate": sum(row["status"] == "completed" for row in rows) / len(rows),
            "median_estimated_tokens": statistics.median(row["tokens"] for row in rows),
            "median_calls": statistics.median(row["calls"] for row in rows),
            "median_steps": statistics.median(row["steps"] for row in rows),
            "raw_receipts": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    print(json.dumps({"environment": "local browser, fixture provider, estimated serialized tokens",
                      "before": summarize(args.before), "after": summarize(args.after)}, indent=2))
