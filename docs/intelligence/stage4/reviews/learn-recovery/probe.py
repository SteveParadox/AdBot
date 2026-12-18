"""Independent, loopback-only lifecycle review of passive read recovery.

Run from the git root. Disposable app archive and SQLite database. The accounting-aware
development harness supplies the simulated model, accounting, worker, browser
and external grader. The independent records, variations and probes below are
not a random sample or a holdout.
"""
import argparse
import asyncio
import ctypes
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import resource
import subprocess
import sys
import tarfile
import tempfile
import time
from unittest.mock import patch

BASE = "04de62cf4ad36849ad0f20706dd87b715c83831c"
DRIVER = "764b4802f4ee2a9dccdf9fcd88ea9a708f6eb268"
RECIPE = dict(signal="Reference service", redirect="Reference service", control="link", busy=False)
TEACHERS = (
    dict(subject="Cedar Mill", field="Height", value="37 m"),
    dict(subject="Bracken Hall", field="Capacity", value="940"),
)
TARGET = dict(subject="Hyacinth Tower", field="Depth", value="28 m")


def load_archive(root, folder, revision, *paths):
    archive = subprocess.check_output(["git", "archive", revision, "--", *paths], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(archive)) as data:
        data.extractall(folder, filter="data")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def reap():
    # Keep only child processes of this invocation in this review's cleanup scope.
    if sys.platform.startswith("linux"):
        try:
            while os.waitpid(-1, os.WNOHANG)[0] > 0:
                pass
        except ChildProcessError:
            pass


async def run(client, emit, baseline):
    import recovery_transfer_probe as harness
    from app.db import Job, Session, MemoryEntry
    from sqlalchemy import select

    async with harness.loopback() as web:
        site = harness.register(client, web)
        history = []

        async def trial(phase, record=TARGET, *, link="See details", case="fresh", limit=12, memory=True,
                        destination=None, steps=2, prefer_link=False):
            original = harness.site_content

            def fixture(*args):
                pages = original(*args)
                pages["/reference"] = pages["/reference"].replace("See details", link)
                if destination:
                    pages["/reference"] = pages["/reference"].replace("/reference/detail", destination)
                return pages

            with patch.object(harness, "site_content", fixture):
                row = await harness.attempt(client, web, site, RECIPE, record, phase,
                                            case=case, limit=limit, memory=memory, step_cap=steps,
                                            prefer_link=prefer_link)
            with Session() as session:
                job = session.scalar(select(Job).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()))
                episode = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id,
                                                                  MemoryEntry.category == "episodic"))
                history.append((job.id, episode.id if episode else None))
                row.update(link=link, cap=steps, prefer_link=prefer_link, proposed="refresh_proposed" in job.execution_state,
                           dispatched="refresh_dispatched" in job.execution_state,
                           counted="refresh_counted" in job.execution_state,
                           episode_strategy=episode.properties.get("strategy") if episode else None,
                           registry=[{key: v.get(key) for key in ("compatible", "state", "uses", "unavailable_reason")}
                                     for v in harness.discover(client, site)])
            emit(row)
            reap()

        for i, teacher in enumerate(TEACHERS):
            await trial("source-" + str(i), teacher)
        if not baseline:
            versions = harness.discover(client, site)
            if len(versions) != 1:
                raise RuntimeError("Expected one candidate after two verified jobs")
            candidate = versions[0]
            harness.review(client, candidate, "approve")

        await trial("unchanged")
        await trial("unchanged-tight", limit=2)
        await trial("record-moved", link="Moved record", case="redirect")
        await trial("record-moved-memory-off", link="Moved record", case="redirect", memory=False)
        await trial("ordinary-three", steps=3)
        await trial("moved-three", steps=3, link="Moved record", case="redirect")
        await trial("new-path-three", steps=3, destination="/reference/manual")
        await trial("link-first-two", case="redirect", prefer_link=True)
        await trial("link-first-three", case="redirect", prefer_link=True, steps=3)
        if baseline:
            return
        response = client.delete("/api/memory/v1/memories/" + history[0][1], params={"namespace": site["id"]})
        emit(dict(check="peer-deleted", status=response.status_code))
        await trial("peer-deleted-tight", limit=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd()
    rev = git("rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}")
    app_tree = git("rev-parse", rev + ":backend/app")
    signature = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    started = time.perf_counter()
    if sys.platform.startswith("linux"):
        assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0
    with args.out.open("x") as log, tempfile.TemporaryDirectory(prefix="render-audit-", dir=root) as temp:
        def emit(row):
            print(json.dumps(row, sort_keys=True, allow_nan=False), file=log, flush=True)

        folder = Path(temp)
        load_archive(root, folder, rev, "backend/app")
        load_archive(root, folder, DRIVER, "scripts/benchmark_stage4_memory.py",
                     "backend/tests/field_transfer_probe.py", "backend/tests/recovery_transfer_probe.py")
        sys.path[0:0] = [str(folder / "scripts"), str(folder / "backend" / "tests")]
        from benchmark_stage4_memory import configure
        config = configure(folder, folder)
        config.update(commit=rev, app_tree=app_tree, driver=DRIVER, script_sha256=signature, models="simulated",
                      tokenizer="ceiling of UTF8 JSON bytes divided by four", real_calls=0, paid_calls=0)
        from app.main import app
        from fastapi.testclient import TestClient
        logging.disable(logging.CRITICAL)
        emit(config)
        try:
            with TestClient(app) as client:
                client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
                asyncio.run(run(client, emit, rev == BASE))
            emit(dict(peak_rss_os_units=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      elapsed_ms=round((time.perf_counter() - started) * 1000, 3)))
        finally:
            reap()
            os.chdir(root)


if __name__ == "__main__":
    main()
