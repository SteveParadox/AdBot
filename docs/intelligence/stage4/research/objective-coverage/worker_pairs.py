"""Run an unchanged worker fault panel against two local Git commits using SQLite."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree


SUITE = "backend/tests/test_research_publication.py"
SHA256 = "7008d32c9776944c68e4fdbcd57c247b1e17e783d240b74df8af3c5505430e9a"


def run(revision, suite):
    with TemporaryDirectory() as scratch:
        path = Path(scratch)
        archive = path / "backend.tar"
        subprocess.run(["git", "archive", "--output", archive, revision, "backend"], check=True)
        with tarfile.open(archive) as files:
            files.extractall(path, filter="data")
        (path / SUITE).write_bytes(suite)
        report = path / "results.xml"
        env = {k: v for k, v in os.environ.items() if not k.startswith("ADBOT_")}
        process = subprocess.run([
            sys.executable, "-B", "-m", "pytest", "-q", "-m", "not browser", "--tb=no",
            "--show-capture=no", "--junitxml", report, "tests/test_research_publication.py",
        ], cwd=path / "backend", env=env, stdout=subprocess.DEVNULL)
        if process.returncode not in (0, 1):
            raise RuntimeError(f"pytest could not run at {revision}")
        trials = []
        for case in ElementTree.parse(report).iter("testcase"):
            status = next((tag for tag in ("failure", "error", "skipped") if case.find(tag) is not None), "passed")
            trials.append({"name": case.get("name"), "status": status, "pytest_seconds": float(case.get("time"))})
        if len(trials) != 31 or any(t["status"] in ("skipped", "error") for t in trials):
            raise RuntimeError(f"Worker panel incomplete at {revision}")
        return {"revision": revision, "passed": sum(t["status"] == "passed" for t in trials), "trials": trials}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("candidate")
    args = parser.parse_args()
    revisions = [subprocess.check_output(["git", "rev-parse", "--verify", value + "^{commit}"],
                                         text=True).strip() for value in (args.before, args.candidate)]
    frozen = subprocess.check_output(["git", "show", revisions[0] + ":" + SUITE])
    if hashlib.sha256(frozen).hexdigest() != SHA256:
        raise ValueError("Worker panel changed")
    before, candidate = [run(revision, frozen) for revision in revisions]
    if [row["name"] for row in before["trials"]] != [row["name"] for row in candidate["trials"]]:
        raise ValueError("Worker cases differ")
    print(json.dumps({"suite_sha256": SHA256, "storage": "SQLite", "provider": "disabled",
                      "before": before, "candidate": candidate}, indent=2))
