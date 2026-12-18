"""Run isolated discovery controls on a checked-out revision."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--cases", nargs="+")
    args = cli.parse_args()
    tree = Path.cwd()
    probe = Path(__file__).resolve().parents[4] / "backend/tests"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    sys.path[:0] = [str(tree / "backend"), str(probe), str(tree / "scripts")]
    from benchmark_stage4_coordination import start

    with tempfile.TemporaryDirectory(prefix="adaptive-") as root:
        engine = start(root)
        try:
            from fastapi.testclient import TestClient
            from app.main import app
            from adaptive_probe import CASES, exercise

            with TestClient(app) as client, args.output.open("x", encoding="utf8") as out:
                client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
                for case in CASES:
                    if args.cases and case.name not in args.cases:
                        continue
                    row = asyncio.run(exercise(client, case))
                    row.update(revision=revision, fixture=hashlib.sha256((probe / "adaptive_probe.py").read_bytes()).hexdigest())
                    print(json.dumps(row), file=out, flush=True)
                    print(case.name, row["status"], row["verified"], row["loads"], row["calls"], flush=True)
        finally:
            engine.dispose()


if __name__ == "__main__":
    run()
