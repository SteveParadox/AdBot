"""Summarize paired measurements and detect changes to observed state."""

import argparse
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median
import sys


def checked_summary(case):
    """Recompute statistics from raw samples without importing either observer."""
    rows = case["samples"]
    for row in rows:
        if (row["observe_calls"] != sum(row["observe_by_method"].values())
                or row["resolve_pair_calls"] != sum(row["resolve_by_method"].values())
                or not 0 <= row["native"] <= row["included"] <= row["candidates"]):
            raise ValueError("Inconsistent method or control counts")
    actual = {}
    for key in ("observe_ms", "resolve_pair_ms", "python_cpu_ms", "tree_cpu_ms",
                "tree_rss_mib", "heartbeat_gap_ms", "observe_calls", "resolve_pair_calls"):
        values = sorted(row[key] for row in rows)
        if not values or not all(isfinite(x) and x >= 0 for x in values):
            raise ValueError(f"Invalid measurements for {key}")
        actual[key] = {"median": round(median(values), 2), "p95": values[ceil(.95 * len(values)) - 1]}
    if actual != case["summary"]:
        raise ValueError("Summary differs from raw measurements")
    return actual


def compare(base, candidate):
    config = ["script_sha256", "playwright", "engine", "browser_version", "repeats", "viewport", "python", "platform", "arch"]
    differences = [key for key in config if base[key] != candidate[key]]
    if differences or base["cases"].keys() != candidate["cases"].keys():
        raise ValueError(f"Incompatible workloads or settings {differences}")
    result = {}
    for label, before in base["cases"].items():
        after = candidate["cases"][label]
        if before["html_sha256"] != after["html_sha256"]:
            raise ValueError(f"HTML changed for {label}")
        a, b = before["samples"], after["samples"]
        if not len(a) == len(b) == base["repeats"]:
            raise ValueError(f"Incomplete samples for {label}")
        changed = [
            i for i, (x, y) in enumerate(zip(a, b), start=1) if x["observation_sha256"] != y["observation_sha256"]
        ]
        left, right = checked_summary(before), checked_summary(after)
        result[label] = {
            "samples": len(a), "changed_observation_trials": changed,
            "retries": [sum(row["attempts"] - 1 for row in rows) for rows in [a, b]],
            "gaps_over_100_ms": [sum(row["heartbeat_gap_ms"] > 100 for row in rows) for rows in [a, b]],
            "baseline": left, "candidate": right,
            "median_reduction_percent": {
                key: round(100 * (1 - right[key]["median"] / value["median"]), 2)
                for key, value in left.items() if value["median"]
            },
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    results = compare(json.loads(args.baseline.read_text()), json.loads(args.candidate.read_text()))
    print(json.dumps(results, indent=2))
    if any(case["changed_observation_trials"] for case in results.values()):
        sys.exit(1)
