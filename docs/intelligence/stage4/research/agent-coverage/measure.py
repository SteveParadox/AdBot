"""Replay the frozen public diagnostic in a fresh SQLite process on Linux."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time


FROZEN = "a88e3ec87263142ac01b4d3924ccd4a20f8d26df091c877ec68512d033d73824"
CASES = Path(__file__).resolve().parents[2] / "reviews/architecture/agent_coverage.py"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cases", type=Path, default=CASES)
    args = parser.parse_args()
    if hashlib.sha256(args.cases.read_bytes()).hexdigest() != FROZEN:
        raise ValueError("Unrecognized diagnostic revision")
    out = args.destination.resolve()
    out.mkdir(parents=True, exist_ok=False)
    raw = out / "rows.json"
    start = time.perf_counter()
    with raw.open("xb") as stream:
        subprocess.run([sys.executable, "-IB", str(args.cases.resolve()), str(args.checkout.resolve())],
                       cwd=out, stdout=stream, check=True)
    elapsed = time.perf_counter() - start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    data = json.loads(raw.read_bytes())
    rows = data.pop("rows")
    if len(rows) != 26 or len({r["id"] for r in rows}) != 26:
        raise ValueError("Incomplete diagnostic")
    summary = {
        **data, "sha256": FROZEN, "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
        "passed": sum(r["pass"] for r in rows), "attempts": len(rows),
        "positive": sum(r["expected_complete"] for r in rows),
        "false_success": sum(r["actual_complete"] and not r["expected_complete"] for r in rows),
        "false_reject": sum(not r["actual_complete"] and r["expected_complete"] for r in rows),
        "simulated_calls": Counter(call for r in rows for call in r["simulated_calls"]),
        "wall_s": elapsed, "usr_s": usage.ru_utime, "sys_s": usage.ru_stime, "rss_kib": usage.ru_maxrss,
    }
    (out / "metrics.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
