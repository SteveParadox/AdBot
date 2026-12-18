"""Execute the same local lease tests against either git snapshot."""

import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

import pytest


ROOT = Path(__file__).resolve().parents[4]
TEST = Path("tests/test_stage4_lease_coordination.py")
ASSIGNMENT = Path("tests/test_stage4_assignment_recovery.py")
REDELIVERY = Path("tests/test_stage4_redelivery.py")
ORIGINAL = [
    "tests/test_api.py::test_expired_worker_recovery_and_fencing",
    "tests/test_api.py::test_simultaneous_claim_has_one_winner",
    "tests/test_api.py::test_global_and_per_domain_capacity",
    "tests/test_api.py::test_durable_schedule_idempotence",
    "tests/test_automation.py::test_manual_release_pause_and_emergency_stop",
    "tests/test_automation.py::test_priority_dependency_and_failed_parent",
    "tests/test_automation.py::test_disabled_integration_and_schedule_backpressure",
    "tests/test_automation.py::test_recovery_budget_and_assignment_expiration",
    "tests/test_automation.py::test_assignment_survives_revisions_and_new_worker_tokens",
    "tests/test_reliability_features.py::test_worker_slow_heartbeat_does_not_block_loop",
    "tests/test_durable_review.py::test_concurrent_admission_allows_exactly_one_live_review",
    "tests/test_durable_review.py::test_policy_is_fresh_after_ownership_check_with_bounded_queries",
    "tests/test_durable_review.py::test_pending_approval_and_pause_stop_new_work",
    "tests/test_durable_review.py::test_recovery_keeps_finished_objections_and_recharges_only_interrupted_work",
]


def docker(*args, env=None):
    return subprocess.check_output(["docker", "--host=unix:///var/run/docker.sock", *args],
                                   stderr=subprocess.DEVNULL, env=env, timeout=45, text=True).strip()


@contextmanager
def fresh_database(name, temp):
    if name == "sqlite":
        yield "sqlite:///" + str(temp / "isolated.db")
        return
    password = secrets.token_urlsafe(32)
    container = docker("run", "--rm", "-d", "--pull=never", "--publish", "127.0.0.1::5432",
                       "--env", "POSTGRES_PASSWORD", "pgvector/pgvector:pg17",
                       env={**os.environ, "POSTGRES_PASSWORD": password})
    try:
        port = int(docker("port", container, "5432/tcp").split(":")[-1])
        for _ in range(60):
            try:
                docker("exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                threading.Event().wait(.3)
        else:
            raise RuntimeError("Temporary database startup failed")
        yield f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/postgres"
    finally:
        docker("stop", "-t", "3", container)


class Results:
    def __init__(self):
        self.rows = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.rows.append({"case": report.nodeid, "phase": report.when, "outcome": report.outcome,
                              "duration_ms": round(1000 * report.duration, 3), **dict(report.user_properties)})


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--database", required=True, choices=["sqlite", "postgres"])
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--original", action="store_true")
    suite.add_argument("--assignment", action="store_true")
    suite.add_argument("--redelivery", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    sha = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options",
                                   args.revision + "^{commit}"], text=True).strip()
    for name in tuple(os.environ):
        if name.startswith("ADBOT_"):
            del os.environ[name]
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    results = Results()
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        with subprocess.Popen(["git", "archive", sha, "backend"], stdout=subprocess.PIPE) as archive:
            with tarfile.open(fileobj=archive.stdout, mode="r|") as tar:
                tar.extractall(temp, filter="data")
            if archive.wait():
                raise RuntimeError("Archive failed")
        os.chdir(temp / "backend")
        sys.path.insert(0, os.getcwd())
        shutil.copyfile(ROOT / "backend" / TEST, TEST)
        extra = REDELIVERY if args.redelivery else ASSIGNMENT if args.assignment else None
        if extra:
            shutil.copyfile(ROOT / "backend" / extra, extra)
        nodes = ORIGINAL if args.original else [str(extra or TEST)]
        with fresh_database(args.database, temp) as uri:
            os.environ["ADBOT_TEST_DATABASE_URL"] = uri
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                start = time.perf_counter()
                status = pytest.main(["-q", "-p", "pytest_asyncio.plugin", "--tb=no", "--disable-warnings", *nodes],
                                     plugins=[results])
                elapsed = round((time.perf_counter() - start) * 1000, 3)
                from app.db import engine
                from sqlalchemy import text
                with engine.connect() as conn:
                    version = conn.scalar(text("select sqlite_version()" if args.database == "sqlite"
                                               else "show server_version"))
                engine.dispose()
            del os.environ["ADBOT_TEST_DATABASE_URL"]
        os.chdir(ROOT)
    print(json.dumps({
        "revision": sha, "database": args.database, "version": version, "python": platform.python_version(),
        "suite": "original" if args.original else "redelivery-review-v1" if args.redelivery else
                 "assignment-review-v1" if args.assignment else "lease-review-v1",
        "model_calls": 0, "browser_actions": 0,
        "test_sha256": hashlib.sha256((ROOT / "backend" / TEST).read_bytes()).hexdigest(),
        **({("redelivery_sha256" if args.redelivery else "assignment_sha256"):
            hashlib.sha256((ROOT / "backend" / extra).read_bytes()).hexdigest()} if extra else {}),
        "pytest_exit": int(status), "elapsed_ms": elapsed, "outcomes": Counter(r["outcome"] for r in results.rows),
        "cases": results.rows,
    }, indent=2))
    return int(status)


if __name__ == "__main__":
    raise SystemExit(run())
