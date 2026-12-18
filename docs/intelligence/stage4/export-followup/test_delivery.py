"""Independent export-delivery exercises. Run from backend in an isolated pytest process."""
# ruff: noqa: E402
import asyncio
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import threading
import time
from types import ModuleType

import pytest
from fastapi import HTTPException
from sqlalchemy import event, insert, select

# Use only the suite's disposable SQLite schema and synthetic local app settings.
os.environ.update(ADBOT_TEST_DATABASE_URL="", ADBOT_TEST_REDIS_URL="")
sys.path.insert(0, str(Path.cwd() / "tests"))
from conftest import database as database
from app import jobs, worker
from app.agent import publication
from app.config import settings
from app.db import (
    AutomationControl, Dataset, DatasetExport, ExtractedRecord, ExtractionSchema, Job, Lease,
    RecordRevision, Website, engine, transaction,
)
from app.extraction import api, exporter

BASE = "2649b5c2aee6506b517ee066173e5b4e7f41775c"
OWNER = "sample workspace"


def prepare(size=100, *, revisions=False, query=None, start=True, order="random", neighbors=0):
    """Queue one real export. Neighboring keys belong to a different dataset."""
    with transaction() as db:
        db.add(Website(id="site", owner=OWNER, name="Local", base_url="https://export.invalid",
                       allowed_domains=["export.invalid"], configuration={"max_duration_seconds": 90}))
        db.add(ExtractionSchema(id="schema", owner=OWNER, version=1, name="sample",
                                definition={"fields": {"name": {"type": "string"}}}))
        db.flush()
        for label in ["a", "b"]:
            db.add(Dataset(id=label, owner=OWNER, website_id="site", schema_id="schema",
                           name=label, options={"retention_days": 10}))
        db.flush()
        rows = [dict(id=f"{i:06}{label}", dataset_id=label, identity=str(i), content_hash=str(i),
                     data={"name": f"{label} 魚 {i:06}"}, original={}, provenance={}, validation_status="valid")
                for label, n in [("a", size), ("b", neighbors)] for i in range(n)]
        if order == "random":
            random.Random(411).shuffle(rows)
        if rows:
            db.execute(insert(ExtractedRecord), rows)
        if revisions and size:
            db.execute(insert(RecordRevision), [dict(record_id=row["id"], number=num,
                                                      data={"value": num}, provenance={})
                                                for row in rows if row["dataset_id"] == "a" for num in (2, 1)])
    key = api.start_export("a", api.ExportInput(include_revisions=revisions, query=query), OWNER)["job_id"]
    pair = jobs.claim()
    assert pair and pair[0] == key
    if start:
        begin(pair)
    return pair


def begin(pair):
    key, token = pair
    with transaction() as db:
        job = db.get(Job, key)
        assert jobs.acquire(db, f"execution:{key}", token, time.time(), deadline=job.lease_until)
        job.execution_state = {**job.execution_state, "worker_started": True}


def root():
    return settings().artifact_dir / "exports"


@pytest.fixture(autouse=True)
def output_dir(monkeypatch, tmp_path):
    assert engine.dialect.name == "sqlite"
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)


def verify(pair, ordered, revisions=False):
    with transaction() as db:
        job, item = db.get(Job, pair[0]), db.get(DatasetExport, pair[0])
        assert exporter.checked_snapshot(job, item)
        path = root() / item.filename
        payload = path.read_bytes()
        assert len(payload) == item.bytes and hashlib.sha256(payload).hexdigest() == item.options["content_sha256"]
        rows = json.loads(payload)["records"]
        assert len(rows) == item.rows == len(ordered)
        assert [row["id"] for row in rows] == [f"{i:06}a" for i in ordered]
        assert [row["data"] for row in rows] == [{"name": f"a 魚 {i:06}"} for i in ordered]
        if revisions:
            assert [[r["data"]["value"] for r in row["revisions"]] for row in rows] == [[1, 2]] * len(ordered)
        return path


def no_receipt(pair):
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, pair[0]).execution_state
    with pytest.raises(HTTPException) as denied:
        api.download(pair[0], OWNER)
    assert denied.value.status_code == 409


def after_close(monkeypatch, callback):
    """Inject a competing action only once, between file close and publication."""
    opening = Path.open
    closed = []

    @contextmanager
    def observed(path, file):
        with file:
            yield file
        if not closed:
            closed.append(path)
            callback(path)

    def opening_file(path, mode="r", *args, **kwargs):
        f = opening(path, mode, *args, **kwargs)
        return observed(path, f) if mode == "xb" and path.parent == root() else f

    monkeypatch.setattr(Path, "open", opening_file)
    return closed


@pytest.mark.parametrize("location", ["foreign", "same"])
def test_late_replacement_is_never_deleted_or_published(monkeypatch, location):
    pair = prepare()
    contents = b'{"records":[]}'
    targets = []

    def replace(path):
        destination = path if location == "same" else path.with_name("parallel.json")
        temporary = path.with_suffix(".part")
        temporary.write_bytes(contents)
        temporary.replace(destination)
        with transaction() as db:
            item = db.get(DatasetExport, pair[0])
            assert item.rows == 100 and not item.filename
            item.filename, item.bytes, item.rows = destination.name, len(contents), 0
        targets.append(destination)

    after_close(monkeypatch, replace)
    with pytest.raises(InterruptedError):
        exporter.export(*pair)
    no_receipt(pair)
    with transaction() as db:
        item = db.get(DatasetExport, pair[0])
        assert (item.filename, item.bytes, item.rows) == (targets[0].name, len(contents), 0)
    assert list(root().iterdir()) == targets and targets[0].read_bytes() == contents


def test_existing_name_is_never_truncated(monkeypatch):
    pair = prepare(101)
    root().mkdir()
    first = root() / "reserved.json"
    first.write_bytes(b"first writer")
    monkeypatch.setattr(exporter, "uid", lambda: "reserved")
    with pytest.raises(FileExistsError):
        exporter.export(*pair)
    assert first.read_bytes() == b"first writer"
    no_receipt(pair)


@pytest.mark.parametrize("action", ["operator", "website", "slot", "dataset", "selection", "stop", "resume"])
def test_pause_between_close_and_commit_rechecks_everything(monkeypatch, action):
    pair = prepare(201, query={"sort": [{"field": "name", "direction": "desc"}], "limit": 200})
    stop = threading.Event()
    waits = []

    def pause(path):
        with transaction() as db:
            db.get(Job, pair[0]).pause_requested = True
            assert db.get(DatasetExport, pair[0]).rows == 200
            assert path.is_file()

    def wait(timeout):
        assert timeout > 0 and not waits
        waits.append(True)
        no_receipt(pair)
        with transaction() as db:
            db.get(Job, pair[0]).pause_requested = False
            if action == "operator":
                db.merge(AutomationControl(id=1, policy={"disabled": ["export"]}))
            if action == "website":
                db.merge(AutomationControl(id=1, policy={"disabled_websites": ["site"]}))
            if action == "slot":
                db.get(Lease, "execution:" + pair[0]).expires_at = 0
            if action == "dataset":
                db.get(Dataset, "a").version += 1
            if action == "selection":
                item = db.get(DatasetExport, pair[0])
                item.options = {**item.options, "columns": ["name"]}
            if action == "stop":
                stop.set()

    staged = after_close(monkeypatch, pause)
    monkeypatch.setattr(stop, "wait", wait)
    if action == "resume":
        exporter.export(*pair, stop)
        assert verify(pair, range(200, 0, -1)) == staged[0]
    else:
        with pytest.raises((InterruptedError, ValueError)):
            exporter.export(*pair, stop)
        no_receipt(pair)
        assert not list(root().iterdir())
    assert waits == [True] and len(staged) == 1
