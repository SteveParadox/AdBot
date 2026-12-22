"""Replay both in-memory providers and the SQLite worker controls on two Git snapshots."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

from summarize import summarize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = "9a09ff009cc2bb5a1290d7a39f9cf33cd9446595"
AFTER = "6d4d6ca0d6e3359548063b351f2ead9fa52761cb"
TEST = "tests/test_provider_response_policy.py"
LOCK = "49afe7a03e63497580554b87fb9df651e25d0814e37d7afea97a8bedb19777c2"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def run(destination, candidate):
    locked = (ROOT / "backend" / TEST).read_bytes()
    if hashlib.sha256(locked).hexdigest() != LOCK:
        raise ValueError("Control file differs from the protocol")
    refs = {"before": BASE, "after": git("rev-parse", "--verify", "--end-of-options",
                                         candidate + "^{commit}").decode().strip()}
    destination.mkdir(parents=True)
    (destination / "revisions.json").write_text(json.dumps(refs, indent=2) + "\n")
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    cpu = str(min(os.sched_getaffinity(0)))
    for label, commit in refs.items():
        with tempfile.TemporaryDirectory() as temp:
            with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", commit, "backend"))) as archive:
                archive.extractall(temp, filter="data")
            work = Path(temp) / "backend"
            (work / TEST).write_bytes(locked)
            name = "provider-split-" + ("final-before" if label == "before" else "release53")
            with (destination / (name + ".log")).open("xb") as output:
                tests = subprocess.run([
                    sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", "-m", "not browser", TEST,
                    "--junitxml=" + str(destination / (name + ".xml")),
                ], cwd=work, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=600)
                if tests.returncode not in {0, 1}:
                    raise ValueError("Unexpected test runner failure")
            for prefix, probe in (("", ROOT / "scripts/provider_review/probe.py"), ("claims-", HERE / "with_claims.py")):
                for trial in (1, 2, 3):
                    path = destination / f"provider-split-{prefix}{label}-p{trial}.log"
                    with path.open("xb") as output:
                        subprocess.run(["taskset", "-c", cpu, sys.executable, "-I", "-B", str(probe), label],
                                       cwd=work, env=env, stdout=output, stderr=subprocess.STDOUT,
                                       check=True, timeout=600)
    summarize(destination, destination / "receipts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--candidate", default=AFTER)
    args = parser.parse_args()
    run(args.destination.resolve(), args.candidate)
