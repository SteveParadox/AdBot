"""Synthetic delivery controls. All URLs refer to local TestClient resources."""
import asyncio
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import pytest
from sqlalchemy import select

from app import jobs, worker
from app.agent.planning import evaluate
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentTask, Dataset, DatasetExport, Job, Lease, Session, Website, transaction
from app.extraction import exporter
from app.extraction.engine import process_record
from app.extraction.persistence import save_page
from conftest import OTHER_AUTH
from test_extraction import normalized, setup_dataset
from test_publication_authority import complete, start  # noqa: F401


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)


def record(request, **facts):
    with Path(os.environ["REVIEW_RECEIPTS"]).open("a") as fp:
        fp.write(json.dumps({"case": request.node.name, **facts}, sort_keys=True) + "\n")


def seed(client, target):
    _, ds = setup_dataset(client, target)
    path = f"/api/extraction/datasets/{ds['id']}"
    assert client.post(path + "/run").is_success
    job_id, token = jobs.claim()
    save_page(job_id, token, target["base_url"], [normalized(name="Synthetic notebook")])
    with transaction() as session:
        job = session.get(Job, job_id)
        job.status, job.lease_until = "completed", 0
        jobs.release_lease(session, job.id, token)
    assert client.get(path + "/records").json()["total"] == 1
    response = client.post(path + "/exports", json={"format": "json"})
    assert response.status_code == 201
    pair = jobs.claim()
    assert pair[0] == response.json()["job_id"]
    return pair


def path_for(job_id):
    with Session() as session:
        row = session.get(DatasetExport, job_id)
        return settings().artifact_dir / "exports" / row.filename if row and row.filename else None


def bytes_id(path):
    if not path or not path.is_file():
        return None
    return path.name, path.stat().st_ino, path.stat().st_mtime_ns, sha256(path.read_bytes()).digest()


def recover(pair):
    with transaction() as session:
        session.get(Job, pair[0]).lease_until = time.time() - 1
        for row in session.scalars(select(Lease).where(Lease.token == pair[1])):
            row.expires_at = time.time() - 1
    jobs.recover_expired()
    fresh = jobs.claim()
    assert fresh and fresh[0] == pair[0] and fresh[1] != pair[1]
    return fresh


def results(client, job_id):
    with Session() as session:
        job = session.get(Job, job_id)
        current = session.get(DatasetExport, job_id)
        state = {
            "state": job.status, "active_lease": bool(job.lease_until and job.lease_until > time.time()),
            "diagnostic": bool(job.error_message and job.execution_state.get("failure")),
            "bound_receipt": bool(job.execution_state.get("export_receipt")),
            "saved_filename": bool(current and current.filename),
            "file_count": len(list((settings().artifact_dir / "exports").iterdir()))
            if (settings().artifact_dir / "exports").is_dir() else 0,
        }
        task = session.get(AgentTask, job_id)
        if task:
            state.update(agent_published=bool(task.result and task.result.get("artifact")),
                         outcome=(job.execution_state.get("objective_outcome") or {}).get("outcome"))
    endpoint = f"/api/extraction/exports/{job_id}/download"
    response = client.get(endpoint)
    state.update(download=response.status_code, other=client.get(endpoint, headers=OTHER_AUTH).status_code)
    state["expected_rows"] = bool(response.is_success and len(response.json().get("records", [])) == 1)
    return state


def check(entry, expected, *, reuse=False):
    assert not entry["active_lease"] and entry["other"] == 404
    assert entry["state"] == expected
    if expected == "completed":
        assert entry["download"] == 200 and entry["expected_rows"] and entry["file_count"] == 1
        if reuse:
            assert entry["same_bytes"]
    else:
        assert entry["download"] != 200
        if expected == "failed":
            assert entry["diagnostic"]


@pytest.mark.parametrize("case", ["fresh", "recorded", "known_abort", "commit_lost", "overdue",
                                  "revision", "reassigned", "tampered", "cancel", "inactive"])
async def test_delivery(client, target, request, case, monkeypatch):
    pair = seed(client, target)
    key = pair[0]
    original = None
    triggered = []
    if case in {"commit_lost", "known_abort"}:
        real = exporter.transaction

        @contextmanager
        def interrupted():
            nonlocal original
            with real() as session:
                yield session
                row = session.get(DatasetExport, key)
                armed = row and row.filename
                if armed:
                    original = bytes_id(settings().artifact_dir / "exports" / row.filename)
                    assert original
                    if case == "known_abort":
                        triggered.append("rollback")
                        raise ConnectionError("Test aborted before commit")
            if armed and case == "commit_lost":
                assert path_for(key)
                triggered.append("committed")
                raise ConnectionError("Test lost acknowledgment after commit")

        with monkeypatch.context() as scope:
            scope.setattr(exporter, "transaction", interrupted)
            try:
                exporter.export(*pair)
            except ConnectionError:
                pass
        assert len(triggered) == 1
    elif case not in {"fresh", "overdue"}:
        exporter.export(*pair)
        original = bytes_id(path_for(key))
        assert original
    durable = bool(path_for(key))
    after = bytes_id(path_for(key))
    before_resume = bool(after and original == after)
    if case != "fresh":
        pair = recover(pair)
    if case == "tampered":
        path = path_for(key)
        path.write_bytes(b"?" * path.stat().st_size)
    elif case == "cancel":
        assert client.post(f"/api/jobs/{key}/cancel").is_success
    elif case in {"revision", "reassigned", "inactive", "overdue"}:
        with transaction() as session:
            row = session.get(DatasetExport, key)
            job = session.get(Job, key)
            dataset = session.get(Dataset, row.dataset_id)
            if case == "revision":
                dataset.version += 1
            elif case == "reassigned":
                session.get(Website, job.website_id).owner = "unassociated"
            elif case == "inactive":
                dataset.active = False
            else:
                job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 5
    await worker.execute(*pair)
    result = results(client, key)
    result.update(durable_before_resume=durable, survived=before_resume,
                  same_bytes=bool(original and original == bytes_id(path_for(key))))
    record(request, **result)
    positive = {"fresh", "recorded", "known_abort", "commit_lost"}
    check(result, "completed" if case in positive else "cancelled" if case == "cancel" else "failed",
          reuse=case in {"recorded", "commit_lost"})
    if case == "known_abort":
        assert not durable and not before_resume


@pytest.mark.parametrize("case", ["resume", "cancel", "reassign"])
async def test_late_pause(client, target, request, case, monkeypatch):
    pair = seed(client, target)
    key = pair[0]
    pending = asyncio.Event()
    original = exporter.ExportRunner.run
    file = []

    async def delayed(runner):
        await original(runner)
        file.append(bytes_id(path_for(key)))
        assert client.post(f"/api/jobs/{key}/pause").is_success
        pending.set()

    monkeypatch.setattr(exporter.ExportRunner, "run", delayed)
    run = asyncio.create_task(worker.execute(*pair))
    try:
        await asyncio.wait_for(pending.wait(), 12)
        for _ in range(100):
            with Session() as session:
                state = session.get(Job, key).status
            if run.done() or state == "paused":
                break
            await asyncio.sleep(.025)
        held = state == "paused" and results(client, key)["download"] != 200
        if case == "reassign":
            with transaction() as session:
                job = session.get(Job, key)
                session.get(Website, job.website_id).owner = "unassociated"
        action = "cancel" if case == "cancel" else "resume"
        client.post(f"/api/jobs/{key}/{action}")
        await asyncio.wait_for(run, 12)
    finally:
        if not run.done():
            run.cancel()
            await asyncio.gather(run, return_exceptions=True)
    result = results(client, key)
    result.update(held=held, writes=len(file), same_bytes=bool(file and file[0] == bytes_id(path_for(key))))
    record(request, **result)
    assert held and len(file) == 1
    check(result, {"resume": "completed", "cancel": "cancelled", "reassign": "failed"}[case], reuse=True)


@pytest.mark.parametrize("case", ["fresh", "restored", "expired_decision", "receipt", "request", "version",
                                  "cancel", "owner", "wrong_bytes", "wrong_metadata"])
async def test_agent_export(client, target, request, case, start, monkeypatch):  # noqa: F811
    _, dataset = setup_dataset(client, target)
    pair = start("Find the launch month for Lark then export JSON with the source.",
                 dataset_id=dataset["id"], output_format="json", memory_enabled=False)
    key = pair[0]
    url = target["base_url"]
    quote = "Lark will launch in December 2027."
    with Session() as session:
        definition = session.get(Job, key).snapshot["extraction"]["definition"]
    item = process_record({"name": quote, "price": "$12.30", "product_url": "/product/1"}, definition, url)
    save_page(*pair, url, [item])
    made = []

    async def generate(runner):
        evidence = {"id": "proof", "url": url, "step_id": 1, "quote": quote}
        evaluate(runner.memory["planning"], {"url": url}, [evidence], dataset_count=runner.dataset_count())
        await runner.export_dataset()
        made.append(bytes_id(path_for(key)))

    if case == "restored":
        await generate(AgentRunner(*pair))
        pair = recover(pair)

    async def run(runner):
        await generate(runner)
        await complete(runner, quote)
        with transaction() as session:
            job = session.get(Job, key)
            row = session.get(DatasetExport, key)
            if case in {"receipt", "request"}:
                job.execution_state = {**job.execution_state, "export_" + case: "0" * 64}
            elif case == "expired_decision":
                task = session.get(AgentTask, key)
                task.objective = "Review the date only. Do not create an artifact."
            elif case == "version":
                session.get(Dataset, dataset["id"]).version += 1
            elif case == "cancel":
                job.cancel_requested = True
            elif case == "owner":
                session.get(Website, job.website_id).owner = "unassociated"
            elif case == "wrong_bytes":
                file = settings().artifact_dir / "exports" / row.filename
                file.write_bytes(b" " * row.bytes)
            elif case == "wrong_metadata":
                row.bytes += 1

    monkeypatch.setattr(AgentRunner, "run", run)
    await worker.execute(*pair)
    result = results(client, key)
    result.update(writes=len(made), same_bytes=bool(made and made[0] == bytes_id(path_for(key))))
    record(request, **result)
    expected = "completed" if case in {"fresh", "restored"} else "cancelled" if case == "cancel" else "failed"
    check(result, expected, reuse=case == "restored")
    assert result["agent_published"] == (expected == "completed")
