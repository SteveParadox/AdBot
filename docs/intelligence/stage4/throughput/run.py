"""Run fixed Git snapshots serially in isolated temporary directories. No shell, no inference secrets."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import time

from fixtures import FAULTS, MIXED

HERE = Path(__file__).resolve().parent
BASE = "ff02191853056399a96a5e8b033ed2bd6a4c2821"
CANDIDATE = "1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816"
GROUPS = ("1:1", "1:2", "1:4", "2:2")
ENVIRONMENT = ("PATH", "HOME", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
               "LD_LIBRARY_PATH", "XDG_DATA_DIRS", "LANG", "LC_ALL", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[3])


def trial(revision, profile, setting, block):
    workers, slots = map(int, setting.split(":"))
    sha = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    tree = git("rev-parse", sha + ":backend/app").decode().strip()
    archive = git("archive", f"{sha}:backend", "app")
    start = time.monotonic()
    row = dict(sha=sha, app=tree, profile=profile, workers=workers, slots=slots, block=block,
               began=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with tempfile.TemporaryDirectory() as root:
        with tarfile.open(fileobj=io.BytesIO(archive)) as members:
            members.extractall(root, filter="data")
        env = {k: os.environ[k] for k in ENVIRONMENT if k in os.environ}
        result = subprocess.run([sys.executable, "-IB", HERE / "probe.py", profile, str(slots), str(workers)],
                                capture_output=True, env=env, cwd=root, text=True)
    row["elapsed_s"] = time.monotonic() - start
    if result.returncode:
        # Print locations and exception types only, never exception details or SQL values.
        print([x.strip() for x in result.stderr.splitlines() if x.strip().startswith('File "')][-6:], flush=True)
        error = result.stderr.splitlines()[-1].split(":")[0] if result.stderr else ""
        row["failure"] = error if error.isidentifier() else f"rc{result.returncode}"
    else:
        row.update(json.loads(result.stdout))
    return row


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--revisions", nargs="+", default=[BASE, CANDIDATE])
    cli.add_argument("--profiles", nargs="+", choices=MIXED + FAULTS, default=MIXED + FAULTS)
    cli.add_argument("--groups", nargs="+", choices=GROUPS, default=GROUPS)
    cli.add_argument("--rounds", type=int, choices=range(1, 5), default=2)
    args = cli.parse_args()
    spec = dict(
        python=platform.python_version(), versions={k: version(k) for k in ("sqlalchemy", "fastapi", "playwright")},
        harness={name: sha256((HERE / name).read_bytes()).hexdigest()
                 for name in ("run.py", "probe.py", "fixtures.py", "meter.py", "PROTOCOL.md")})
    with args.output.open("x") as out:
        print(json.dumps(spec), file=out, flush=True)
        for block in range(args.rounds):
            for profile in args.profiles:
                for group in (args.groups if profile in MIXED else ["2:2"]):
                    for sha in args.revisions[::(-1 if block % 2 else 1)]:
                        row = trial(sha, profile, group, block)
                        print(json.dumps(row, separators=(",", ":"), allow_nan=False), file=out, flush=True)
                        print(block, row["sha"][:7], profile, group, row.get("failure", "done"),
                              round(row["elapsed_s"], 2), flush=True)
                        if "failure" in row:
                            raise SystemExit(1)
