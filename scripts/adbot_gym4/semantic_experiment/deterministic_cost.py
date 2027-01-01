"""Deterministic CPU microbenchmark. One process per workload, no predictions persisted."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import time


def run(root, workload):
    cases = {
        "simple": (1000, "List all note tools.", "A note tool."),
        "multi": (
            1000,
            "List all note tools that support image export and record audio without subscriptions.",
            "A note tool. We support image export. We record audio. No subscriptions.",
        ),
        "repeated": (200, "List all note tools that support image export.", "A note tool. " + "note tool " * 127),
    }
    size, objective, text = cases[workload]
    src = root / "backend/app/agent/membership.py"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    sha = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    sys.path.insert(0, str(root / "backend"))
    start = time.perf_counter_ns()
    from app.agent.membership import interpret, assess

    goal = interpret(objective, "note tools")
    cold = time.perf_counter_ns() - start
    durations = []
    outcomes = Counter()
    cpu = time.process_time_ns()
    begin = time.perf_counter_ns()
    for i in range(size):
        t = time.perf_counter_ns()
        outcome = assess(goal, f"Elm {i:04d}", text)
        durations.append((time.perf_counter_ns() - t) * 1e-6)
        outcomes[outcome.prediction] += 1
    elapsed = time.perf_counter_ns() - begin
    used = time.process_time_ns() - cpu
    if hashlib.sha256(src.read_bytes()).hexdigest() != digest:
        raise ValueError("Source changed while running")
    vals = sorted(durations)
    return dict(
        workload=workload,
        python=platform.python_version(),
        checkout=sha,
        membership_sha256=digest,
        chars=len(text),
        n=size,
        predictions=outcomes,
        cold_import_ms=cold * 1e-6,
        elapsed_s=elapsed * 1e-9,
        cpu_s=used * 1e-9,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        median_ms=statistics.median(vals),
        p95_ms=vals[math.ceil(size * 0.95) - 1],
        warm_rows_s=size * 1e9 / elapsed,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("case", choices=("simple", "multi", "repeated"))
    args = p.parse_args()
    print(json.dumps(run(args.root.resolve(), args.case), sort_keys=True))
