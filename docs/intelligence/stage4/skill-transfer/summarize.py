"""Aggregate an unmodified stage4-field-selection-v1 worker probe.

Usage: python summarize.py baseline.json pilot.json pre-review.json reviewed.json candidate.json > summary.json
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median
import sys


PHASES = ("training", "memory_off", "candidate", "memory_off_limited", "candidate_limited",
          "approved", "approved_limited", "format_change", "bad_citation", "retired", "retired_limited")


def wilson(count, total):
    """Descriptive interval using one result per source-target pair."""
    z, p = 1.959963984540054, count / total
    center = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * sqrt((p * (1 - p) + z * z / (4 * total)) / total) / (1 + z * z / total)
    return [round(max(0., center - half), 4), round(min(1., center + half), 4)]


def stats(group):
    counts = {key: sum(a[key] for a in group) for key in (
        "verified", "supported", "false_success", "admitted", "input_bytes", "input_estimate", "output_estimate",
        "loads", "steps")}
    tasks = sorted({a["task"] for a in group})
    by_task = {name: sum(a["verified"] for a in group if a["task"] == name) for name in tasks}
    repeats = len(group) // len(tasks)
    all_trials = sum(count == repeats for count in by_task.values())
    assert all(sum(a["task"] == name for a in group) == repeats for name in tasks)
    result = {
        "attempts": len(group), "pairs": len(tasks), "repeats": repeats,
        "verified_by_pair": by_task, "pairs_verified_every_trial": all_trials,
        "wilson95_pairs_verified_every_trial": wilson(all_trials, len(tasks)),
        **counts, "purposes": Counter(call for a in group for call in a["calls"]),
        "calls_per_verified_objective": (round(counts["admitted"] / counts["verified"], 3)
                                         if counts["verified"] else None),
    }
    for key in ("elapsed_ms", "cpu_ms"):
        numbers = sorted(a[key] for a in group)
        result[key] = {"median": round(median(numbers), 3), "p95_nearest_rank": numbers[ceil(.95 * len(group)) - 1]}
    return result


def summarize(filename):
    raw = json.loads(Path(filename).read_bytes())
    assert raw["suite"] == "stage4-field-selection-v1"
    assert raw["environment"]["real_calls"] == raw["environment"]["paid_calls"] == 0
    attempts = raw["attempts"]
    blocks = defaultdict(dict)
    for a in attempts:
        bucket = blocks[a["trial"], a["task"]]
        assert a["mode"] not in bucket
        assert a["admitted"] == len(a["calls"]) <= a["allowance"]
        assert (a["terminal"] == "completed") == (a["verified"] or a["false_success"])
        assert not a["verified"] or (a["supported"] and a["calls"].count("verify") == 1)
        bucket[a["mode"]] = a
    assert blocks and all(tuple(block) == PHASES for block in blocks.values())
    assert all(len({block[k]["allowance"] for k in PHASES if not k.endswith("_limited")}) == 1
               for block in blocks.values())
    assert all(len({block[k]["allowance"] for k in PHASES if k.endswith("_limited")}) == 1
               and block["approved_limited"]["allowance"] == 1 for block in blocks.values())
    summary = {
        "commit": raw["environment"]["commit"],
        "capture_sha256": sha256((json.dumps(raw, indent=2) + "\n").encode()).hexdigest(),
        "attempts": len(attempts), "pairs": len({a["task"] for a in attempts}),
        "trials": len({a["trial"] for a in attempts}), "elapsed_ms": raw["elapsed_ms"],
        "peak_python_rss_kib": raw["peak_rss_os_units"], "candidates": sum(a.get("candidates", 0) for a in attempts),
        "completed": sum(a["terminal"] == "completed" for a in attempts),
        **{k: sum(a[k] for a in attempts) for k in ("false_success", "verified", "supported", "loads", "steps",
                                                    "admitted", "input_bytes", "input_estimate", "output_estimate")},
        "modes": {mode: stats([block[mode] for block in blocks.values()]) for mode in PHASES},
    }
    return summary


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(json.dumps({Path(name).stem: summarize(name) for name in sys.argv[1:]}, indent=2))
