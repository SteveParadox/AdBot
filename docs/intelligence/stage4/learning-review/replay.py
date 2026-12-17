"""Run one review probe against an isolated git snapshot. Emit counts only."""

import argparse
import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


ROOT = Path(__file__).resolve().parents[4]
SETUP = "tests/test_outbound.py::test_local_connect_proxy_auth_and_pinned_address"
MEMORY = "tests/test_stage4_memory.py::test_instruction_variants_rejected_on_ingestion_and_read"


class Results:
    def __init__(self):
        self.calls = []
        self.manager_constructed = False

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_call(self, item):
        if item.nodeid != SETUP:
            return
        from app import outbound

        # Exercise registration only. Neither bind nor connect to a socket.
        patch = pytest.MonkeyPatch()
        item.addfinalizer(patch.undo)
        fake = SimpleNamespace(sockets=[SimpleNamespace(getsockname=lambda: ("127.0.0.1", 59371))],
                               close=lambda: None, wait_closed=AsyncMock())
        patch.setattr(asyncio, "start_server", AsyncMock(return_value=fake))
        patch.setattr(asyncio, "open_connection", AsyncMock(side_effect=AssertionError))
        constructor = outbound.Manager.__init__

        def initialize(*args, **kwargs):
            constructor(*args, **kwargs)
            self.manager_constructed = True
            pytest.skip("setup only, stopped after construction")

        patch.setattr(outbound.Manager, "__init__", initialize)

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.calls.append({"test": report.nodeid.partition("[")[0], "phase": report.when,
                               "outcome": report.outcome})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("case", choices=["alone", "ordered", "review", "recovery"])
    args = parser.parse_args()
    os.chdir(ROOT)
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}"], text=True
    ).strip()
    os.environ["ADBOT_AI_PROVIDER"] = "disabled"
    os.environ.pop("ADBOT_GROQ_API_KEY", None)
    with tempfile.TemporaryDirectory() as temporary:
        with subprocess.Popen(["git", "archive", sha, "backend"], stdout=subprocess.PIPE) as archive:
            with tarfile.open(fileobj=archive.stdout, mode="r|") as tar:
                tar.extractall(temporary, filter="data")
            if archive.wait():
                raise RuntimeError("git archive failed")
        os.chdir(Path(temporary) / "backend")
        sys.path.insert(0, os.getcwd())
        if args.case in {"review", "recovery"}:
            path = "tests/test_stage4_memory_review.py" if args.case == "review" else "tests/test_stage4_recovery_review.py"
            shutil.copyfile(ROOT / "backend" / path, path)
            nodes = [path]
        else:
            nodes = [SETUP, MEMORY] if args.case == "ordered" else [MEMORY]
        results = Results()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = pytest.main(["-q", "--tb=no", "--disable-warnings", *nodes], plugins=[results])
        os.chdir(ROOT)
    print(json.dumps({"revision": sha, "case": args.case, "manager_constructed": results.manager_constructed,
                      "calls": results.calls, "pytest_exit": int(status)}, sort_keys=True))
    return int(status)


if __name__ == "__main__":
    raise SystemExit(main())
