#!/usr/bin/env python3
"""Re-evaluate a local AdBot checkout without touching either recorded baseline."""

import argparse
from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import summary  # noqa: E402
from run import PANELS  # noqa: E402

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Local AdBot checkout containing backend/app")
    args = parser.parse_args()
    checkout = args.checkout.resolve(strict=True)
    if not (checkout / "backend/app/agent/runner.py").is_file():
        parser.error("Missing backend/app/agent/runner.py")
    os.environ.pop("ADBOT_GROQ_API_KEY", None)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    sha = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=checkout, text=True).strip()
    work = HERE / "replays" / f"{sha[:12]}-{time.time_ns()}"
    work.mkdir(parents=True, exist_ok=False)
    print(work, flush=True)
    env = dict(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONHASHSEED="0",
        PYTHONUTF8="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    failed = []
    runtime = []
    for panel in PANELS:
        out = work / f"{panel}-candidate.jsonl"
        start = time.monotonic()
        with out.open("w") as stream:
            proc = subprocess.Popen(
                [sys.executable, "-B", str(HERE / f"{panel}.py"), str(checkout)],
                cwd=work,
                env=env,
                stdout=stream,
            )
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        expected = len((HERE / f"{panel}-i0.jsonl").read_text().splitlines())
        count = len(out.read_text().splitlines())
        if proc.returncode or count != expected:
            failed.append(panel)
        record = dict(
            panel=panel,
            attempts=count,
            expected_attempts=expected,
            exit_code=proc.returncode,
            sha=sha,
            wall_seconds=round(time.monotonic() - start, 4),
            cpu_seconds=round(usage.ru_utime + usage.ru_stime, 4),
            peak_rss_kib=usage.ru_maxrss,
        )
        runtime.append(record)
        print(panel, count, "incomplete" if panel in failed else "replayed", flush=True)
    (work / "runtime.jsonl").write_text("".join(json.dumps(x) + "\n" for x in runtime))
    data = {
        "sha": sha,
        "checkout": str(checkout),
        "incomplete_panels": failed,
        "checksums": {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in sorted([*HERE.glob("*.py"), *work.glob("*.jsonl")])
        },
    }
    if not failed:
        summary.HERE = work
        data["candidate"] = summary.revision("candidate")
        data["reference"] = json.loads((HERE / "aggregate.json").read_text())["revision"]
    (work / "comparison.json").write_text(json.dumps(data, indent=2) + "\n")
    if failed:
        raise SystemExit("At least one panel could not run fully. Inspect the failures before comparing.")
    print(
        "Review the results, including retained disputes and the strategy traces, in",
        work / "comparison.json",
    )


if __name__ == "__main__":
    main()
