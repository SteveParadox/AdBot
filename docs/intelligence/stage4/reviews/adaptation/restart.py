"""Six follow-up worker controls. Inject recovery exceptions after successful writes to SQLite."""

import argparse
import asyncio
from contextlib import chdir
from copy import deepcopy
import hashlib
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect  # noqa: E402


async def attempt(client, site, server, case, calls):
    from app import worker
    from app.agent import planning
    from app.agent.runner import AgentRunner
    from app.browser import BrowserCrashed
    from app.db import Job, transaction
    from app.jobs import claim

    original_plan = AgentRunner.prepare_plan
    original_reconcile = planning.reconcile_observations
    execute = worker.execute
    interrupts, events = [], []

    async def interrupt_first(runner, *args, **kwargs):
        await original_plan(runner, *args, **kwargs)
        if not interrupts and (runner.memory.get("recent_actions") or runner.memory.get("failures")):
            interrupts.append("after_first_action")
            server.pages.update(case.get("after_first_interrupt", {}))
            raise BrowserCrashed("Synthetic browser interruption between completed read and decision")

    def interrupt_second(*args, **kwargs):
        result = original_reconcile(*args, **kwargs)
        if len(interrupts) == 1:
            interrupts.append("during_reconciliation")
            raise BrowserCrashed("Synthetic browser interruption while restoring dependencies")
        return result

    async def process(job_id, token, io=None, *, retire=False):
        if io is not None:
            return await execute(job_id, token, io, retire=retire)
        for turn in range(3):
            await execute(job_id, token)
            with transaction() as session:
                job = session.get(Job, job_id)
                events.append([job.status, job.retry_count, job.pages_visited, len(calls)])
                if job.status != "queued":
                    return
            if turn < 2:
                retry = claim()
                assert retry and retry[0] == job_id
                token = retry[1]

    with (
        patch.object(AgentRunner, "prepare_plan", interrupt_first),
        patch.object(planning, "reconcile_observations", interrupt_second),
        patch.object(worker, "execute", process),
    ):
        outcome = await collect.web_job(client, site, server, deepcopy(case), calls)
    return {**outcome, "interrupts": interrupts, "worker": events}


def run():
    from fastapi.testclient import TestClient

    from app.agent.model import ModelClient
    from app.config import settings
    from app.db import Base, engine
    from app.main import app

    Base.metadata.create_all(engine)
    cfg = settings()
    results, calls = {}, []
    with ThreadingHTTPServer(("127.0.0.1", 0), collect.Handler) as server:
        server.hits, server.pages, server.named = [], {}, False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (
                patch.object(cfg, "fixture_mode", True),
                patch.object(cfg, "fixture_port", server.server_port),
                patch.object(cfg, "ai_provider", "local"),
                patch.object(ModelClient, "request", collect.simulated(calls)),
                TestClient(app) as client,
            ):
                client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
                site = (
                    client.post(
                        "/api/websites",
                        json={
                            "name": "Interrupted read fixture",
                            "base_url": f"http://127.0.0.1:{server.server_port}/",
                            "allowed_domains": ["127.0.0.1"],
                            "authorized": True,
                            "configuration": {
                                "max_pages": 8,
                                "max_depth": 3,
                                "delay_seconds": 0.1,
                                "screenshots": False,
                                "retries": 2,
                                "discover_links": False,
                                "max_duration_seconds": 180,
                                "excluded_patterns": ["*/forbidden"],
                            },
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                for case in collect.read("restart-inputs.json"):
                    value = asyncio.run(attempt(client, site, server, case, calls))
                    results[case["id"]] = value
                    print(case["id"], value["outcome"], value["worker"], flush=True)
        finally:
            server.shutdown()
            thread.join()
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("outfile", type=Path)
    args = parser.parse_args()
    target = args.outfile.resolve()
    if not re.fullmatch("[a-f0-9]{40}", args.revision):
        raise ValueError("Use an exact commit SHA")
    source = subprocess.check_output(["git", "archive", args.revision, "backend/app"])
    with tempfile.TemporaryDirectory() as directory, chdir(directory):
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(directory, filter="data")
        collect.exercise(args.revision, Path("metadata.json"), [])
        result = {
            "revision": args.revision,
            "inputs": {
                name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                for name in ("restart-inputs.json", "restart.py", "collect.py")
            },
            "restart": run(),
        }
        target.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
