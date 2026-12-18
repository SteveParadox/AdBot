"""Run the frozen public shopping adapter in an isolated local process.

Run from the repository root as documented in README.md.
Each adapter call includes a fresh Research.run and a checkpoint replay.
"""
import asyncio
import hashlib
import json
import math
from pathlib import Path
import resource
import statistics
import sys
import time


ADAPTER = Path(__file__).resolve().parents[1] / "architecture-audit"
SHA256 = {
    "shopping_checks.py": "af9edbdf6759095c91284d65430ad7c9059fdae5b56b0cfeb4520e718f383276",
    "source_tree.py": "2e88963fc4aace014e762e4125bfa7cd0895a33a6bcc6a0674e801b33dffb74e",
}
REPETITIONS = 5


def distribution(values):
    return {"median_ms": round(statistics.median(values), 3),
            "p95_ms": sorted(values)[math.ceil(0.95 * len(values)) - 1]}


def main():
    for filename, expected in SHA256.items():
        if hashlib.sha256((ADAPTER / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"{filename} has changed. Pin the original adapter before comparing.")
    sys.path.insert(0, str(ADAPTER))
    from shopping_checks import QUESTIONS, record, revision

    rows = []
    for question in QUESTIONS:
        elapsed, cpu = [], []
        first = None
        for _ in range(REPETITIONS):
            started = time.monotonic_ns()
            process = time.process_time_ns()
            result = asyncio.run(record(*question))
            cpu.append(round((time.process_time_ns() - process) / 1_000_000, 3))
            elapsed.append(round((time.monotonic_ns() - started) / 1_000_000, 3))
            if first is None:
                first = result
            elif result != first:
                raise ValueError(f"Non-repeatable traces for {question[0]}")
        rows.append({**first, "wall_ms": elapsed, "cpu_ms": cpu})
    print(json.dumps({
        "revision": revision, "adapter_sha256": SHA256, "python": sys.version.split()[0],
        "platform": sys.platform, "peak_process_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "unique_prompts": len(rows), "runs_per_prompt": REPETITIONS, "replays_per_run": 1,
        "simulated_calls": REPETITIONS * sum(len(row["simulated_calls"]) for row in rows),
        "wall": distribution([value for row in rows for value in row["wall_ms"]]),
        "cpu": distribution([value for row in rows for value in row["cpu_ms"]]),
        "rows": rows,
    }, indent=2))


if __name__ == "__main__":
    main()
