"""Time the same independent public research probes against three trusted checkouts."""

import argparse
import asyncio
import hashlib
import json
from math import ceil
from pathlib import Path
import resource
import runpy
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


PROBE = "5d71607519ec79a3cac3cec4844721d985ff30a9de2e758005ea27b4a9de5633"
NAMES = ("main", "before", "candidate")
REPEATS = 5


async def sample(probe, tree):
    if hashlib.sha256(probe.read_bytes()).hexdigest() != PROBE:
        raise ValueError("Independent probe changed")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "backend/app"], cwd=tree, check=True)
    sys.argv = [str(probe), str(tree)]
    panel = runpy.run_path(str(probe))
    first, runs = None, []
    for _ in range(REPEATS):
        observations, wall, cpu = [], [], []
        for case in panel["CASES"]:
            started, ticks = time.perf_counter_ns(), time.process_time_ns()
            observations.append(await panel["record"](*case))
            cpu.append(time.process_time_ns() - ticks)
            wall.append(time.perf_counter_ns() - started)
        if first is None:
            first = observations
        elif observations != first:
            raise ValueError(f"Different adjudication on repeat at {revision}")
        runs.append({"wall_ns": wall, "cpu_ns": cpu})
    return {"revision": revision, "rows": first, "timings": runs,
            "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def percentiles(samples):
    return {"median_ms": round(median(samples) / 1e6, 4),
            "p95_ms": round(sorted(samples)[ceil(.95 * len(samples)) - 1] / 1e6, 4)}


def compare(probe, trees):
    paths = dict(zip(NAMES, trees, strict=True))
    outcomes, timings = {}, []
    # A fresh interpreter per block isolates module state. Reverse the
    # second pass to vary which revision sees the host's initial load.
    with TemporaryDirectory() as scratch:
        for name in NAMES + NAMES[::-1]:
            data = json.loads(subprocess.check_output([
                sys.executable, "-IB", str(Path(__file__).resolve()), str(probe), str(paths[name]), "--sample",
            ], cwd=scratch))
            record = {"revision": data.pop("revision"), "rows": data.pop("rows")}
            if outcomes.setdefault(name, record) != record:
                raise ValueError(f"Different adjudication on repeat at {name}")
            timings.append({"variant": name, **data})
    for name, record in outcomes.items():
        rows = record["rows"]
        if [r["id"] for r in rows] != [r["id"] for r in outcomes["main"]["rows"]]:
            raise ValueError("Case ordering changed")
        blocks = [block for block in timings if block["variant"] == name]
        trials = [run for block in blocks for run in block["timings"]]
        record["summary"] = {
            "distinct_scenarios": len(rows), "paired_attempts": len(rows) * len(trials),
            "correct": sum(r["pass"] for r in rows), "positives": sum(r["expected_complete"] for r in rows),
            "false_complete": sum(not r["expected_complete"] and r["actual_complete"] for r in rows),
            "false_partial": sum(r["expected_complete"] and not r["actual_complete"] for r in rows),
            "unchanged_on_recovery": sum(r["quality"] == r["replayed_quality"] and
                                         r["replayed_answer_unchanged"] for r in rows),
            "simulated_calls_per_pass": sum(len(r["simulated_calls"]) for r in rows),
            "peak_rss_kib_linux": max(block["peak_rss_kib_linux"] for block in blocks),
            **{key: percentiles([n for trial in trials for n in trial[key + "_ns"]]) for key in ("wall", "cpu")},
        }
    return {"probe_sha256": PROBE, "python": sys.version.split()[0],
            "environment": "Synthetic documents, simulated proposal and verification. Search is already complete.",
            "browser_actions": 0, "provider_calls": 0, "input_tokens": 0, "output_tokens": 0,
            "inference_cost_usd": 0, "variants": outcomes, "blocks": timings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("trees", type=Path, nargs="+", help="Main, pre-change and candidate checkouts in order")
    parser.add_argument("--sample", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    probe = options.probe.resolve(strict=True)
    trees = [tree.resolve(strict=True) for tree in options.trees]
    if options.sample:
        print(json.dumps(asyncio.run(sample(probe, trees[0]))))
    else:
        print(json.dumps(compare(probe, trees), indent=2))
