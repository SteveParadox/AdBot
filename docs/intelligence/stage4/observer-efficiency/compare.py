"""Summarize paired measurements and detect changes to observed state."""

import argparse
import json
from pathlib import Path
import sys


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
        left, right = before["summary"], after["summary"]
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
