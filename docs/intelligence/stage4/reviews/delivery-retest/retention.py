"""Supplementary retention, read response, commit and approval controls."""
import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app import jobs, worker
from app.agent import effects
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, DatasetExport, Job, Session, Website, transaction
from app.extraction import exporter
from app.extraction.api import download
from app.security import PolicyError
from audit_helpers import bytes_id, check, isolated, path_for, record, recover, results, seed, start  # noqa: F401
from conftest import OTHER_AUTH
from test_effect_receipts import REQUEST, commit, reserve, setup_step
from test_publication_authority import complete


@pytest.mark.parametrize("case", [
    "pre_receipt", "pre_count", "unsupported", "options", "scope", "filename", "intent", "reassigned", "range",
])
async def test_format(client, target, request, case):
    pair = seed(client, target)
    key = pair[0]
    await worker.execute(*pair)
    endpoint = f"/api/extraction/exports/{key}/download"
    source = path_for(key)
    data = source.read_bytes()
    assert len(data) > 20
    with transaction() as session:
        job = session.get(Job, key)
        owner = job.owner
        artifact = session.get(DatasetExport, key)
        if case in {"pre_receipt", "pre_count"}:
            # The pre-receipt writer had no format marker or intent binding.
            job.snapshot = {k: v for k, v in job.snapshot.items() if k != "export_intent"}
            job.execution_state = {k: v for k, v in job.execution_state.items()
                                   if k not in {"export_receipt", "export_request", "export_intent"}}
            artifact.options = {k: v for k, v in artifact.options.items()
                                if k not in {"content_sha256", "receipt_version"}}
            if case == "pre_count":
                artifact.bytes = 0
        elif case == "unsupported":
            artifact.options = {**artifact.options, "receipt_version": 100}
        elif case == "options":
            artifact.options = []
        elif case == "scope":
            artifact.options = {**artifact.options, "selected_record_ids": ["unattested"]}
        elif case == "filename":
            job.execution_state = {**job.execution_state, "export_filename": "different.json"}
        elif case == "intent":
            job.execution_state = {**job.execution_state, "export_intent": "inconsistent"}
        elif case == "reassigned":
            session.get(Website, job.website_id).owner = "unassociated"

    other = client.get(endpoint, headers=OTHER_AUTH)
    retired = None
    if case == "range":
        prepared = download(key, owner)
        temporary = getattr(prepared, "snapshot", None)
        source.write_bytes(b"x" * len(data))
        local = TestClient(prepared, raise_server_exceptions=False)
        try:
            response = local.get("/", headers={"Range": "bytes=3-14"})
        finally:
            local.close()
        retired = temporary is None or (temporary.closed and not Path(temporary.name).exists())
        match = response.content == data[3:15]
    else:
        local = TestClient(client.app, raise_server_exceptions=False)
        try:
            response = local.get(endpoint, headers=client.headers)
        finally:
            local.close()
        match = response.content == data
    record(request, download=response.status_code, other=other.status_code, same_bytes=match, snapshot_retired=retired)
    assert other.status_code == 404
    if case in {"pre_receipt", "pre_count"}:
        assert response.status_code == 200 and match
    elif case == "range":
        assert response.status_code == 206 and match and retired
    else:
        assert response.status_code in {404, 409}


@pytest.mark.parametrize("case", ["fresh", "pending", "unexpired", "expired"])
async def test_cleanup(client, target, request, case):
    pair = seed(client, target)
    key = pair[0]
    if case == "pending":
        exporter.export(*pair)
    else:
        await worker.execute(*pair)
    path = path_for(key)
    old = time.time() - settings().extraction_export_ttl_seconds - 30
    orphan = path.with_name("unreferenced.json")
    orphan.write_bytes(b"{}")
    os.utime(orphan, (old, old))
    if case != "fresh":
        os.utime(path, (old, old))
    original = bytes_id(path)
    with transaction() as session:
        artifact = session.get(DatasetExport, key)
        assert artifact.expires_at > time.time()
        if case == "expired":
            artifact.expires_at = time.time() - 1
    with transaction() as session:
        exporter.cleanup(session)
    present = path.exists()
    if case == "pending":
        await worker.execute(*recover(pair))
    result = results(client, key)
    result.update(retained=present, orphan_removed=not orphan.exists(),
                  same_bytes=original == bytes_id(path_for(key)))
    record(request, **result)
    assert not orphan.exists()
    if case == "expired":
        assert not present and result["download"] != 200
    else:
        check(result, "completed", reuse=True)


@pytest.mark.parametrize("case", ["ack_lost", "unreadable"])
async def test_interruption(client, target, request, case, monkeypatch):
    pair = seed(client, target)
    key = pair[0]
    committed = []
    real = exporter.transaction

    def unavailable(*args, **kwargs):
        raise ConnectionError("Temporary test database interruption")

    @contextmanager
    def interrupt():
        with real() as session:
            yield session
            artifact = session.get(DatasetExport, key)
            armed = artifact and artifact.filename
        if armed:
            committed.append(bytes_id(path_for(key)))
            if case == "unreadable":
                monkeypatch.setattr(exporter, "Session", unavailable, raising=False)
            raise ConnectionError("Commit acknowledged late")

    with monkeypatch.context() as scope:
        scope.setattr(exporter, "transaction", interrupt)
        if case == "ack_lost":
            await worker.execute(*pair)
        else:
            try:
                exporter.export(*pair)
            except ConnectionError:
                pass
    assert len(committed) == 1 and committed[0]
    if case == "unreadable":
        monkeypatch.setattr(exporter, "Session", Session, raising=False)
        await worker.execute(*recover(pair))
    result = results(client, key)
    result.update(same_bytes=bytes_id(path_for(key)) == committed[0])
    record(request, **result)
    check(result, "completed", reuse=True)


@pytest.mark.parametrize("case", ["open", "paused", "cancelled", "lease", "deadline", "retired"])
async def test_operator_answer(client, start, request, case):  # noqa: F811
    pair = start(REQUEST, allow_form_input=True, memory_enabled=False)
    key = pair[0]
    AgentRunner(*pair)
    step = setup_step(key)
    with transaction() as session:
        job = session.get(Job, key)
        task = session.get(AgentTask, key)
        task.pending_step_id = step
        session.get(AgentStep, step).status = "waiting_user"
        job.status = "paused" if case == "paused" else "waiting_user"
        if case in {"lease", "retired"}:
            job.lease_until = time.time() - 1
        if case == "deadline":
            budget = {**task.memory["adaptive_budget"], "deadline": time.time() - 1}
            task.memory = {**task.memory, "adaptive_budget": budget}
    if case == "cancelled":
        assert client.post(f"/api/jobs/{key}/cancel").is_success
    if case == "retired":
        jobs.recover_expired()
    endpoint = f"/api/agent/tasks/{key}/review"
    reply = {"approved": True, "step_id": step}
    other = client.post(endpoint, headers=OTHER_AUTH, json=reply)
    first = client.post(endpoint, json=reply)
    second = client.post(endpoint, json=reply)
    with Session() as session:
        answered = session.get(AgentStep, step).approved is True
    record(request, accepted=answered, first=first.status_code, repeat=second.status_code, other=other.status_code)
    assert other.status_code == 404 and second.status_code == 409
    assert answered == first.is_success == (case in {"open", "paused"})


@pytest.mark.parametrize("case", [
    "approved", "withdrawn", "changed", "cancelled", "reassigned", "deadline", "uncertain", "late_withdrawal",
])
async def test_action_boundary(client, start, request, case, monkeypatch):  # noqa: F811
    pair = start(REQUEST, allow_form_input=True, memory_enabled=False)
    key = pair[0]
    handoffs = []
    denied = []
    attempted = []

    async def run(runner):
        step = setup_step(key)
        live = (*pair, step)
        with transaction() as session:
            session.get(AgentStep, step).approved = True
        receipt = reserve(live)
        if case == "cancelled":
            assert client.post(f"/api/jobs/{key}/cancel").is_success
        with transaction() as session:
            row = session.get(AgentStep, step)
            job = session.get(Job, key)
            task = session.get(AgentTask, key)
            if case == "withdrawn":
                row.approved = False
            elif case == "changed":
                row.observation = {**row.observation, "elements": []}
            elif case == "reassigned":
                session.get(Website, job.website_id).owner = "unassociated"
            elif case == "deadline":
                budget = {**task.memory["adaptive_budget"], "deadline": time.time() - 1}
                task.memory = {**task.memory, "adaptive_budget": budget}

        for _ in range(2):
            attempted.append(True)
            try:
                handoffs.append(await runner.dispatch_effect(step, receipt))
            except (InterruptedError, PolicyError):
                denied.append(True)
        if not handoffs or case == "uncertain":
            raise InterruptedError("No verified response")
        commit(live, receipt)
        await complete(runner, "Registration received.")
        if case == "late_withdrawal":
            with transaction() as session:
                session.get(AgentStep, step).approved = False

    monkeypatch.setattr(AgentRunner, "run", run)
    await asyncio.wait_for(worker.execute(*pair), 12)
    jobs.recover_expired()
    with Session() as session:
        job = session.get(Job, key)
        state = job.status
        receipt = effects.summary(job.execution_state)
        outcome = (job.execution_state.get("objective_outcome") or {}).get("outcome")
        released = bool(session.get(AgentTask, key).result)
    assert len(attempted) == 2
    record(request, state=state, handoffs=len(handoffs), blocked=len(denied), outcome=outcome,
           confirmed=receipt["confirmed"], uncertain=receipt["uncertain"], result_present=released)
    assert len(handoffs) == int(case in {"approved", "uncertain", "late_withdrawal"})
    assert len(handoffs) + len(denied) == 2
    assert (state == "completed") == (outcome == "verified_complete") == (case == "approved")
    if case == "uncertain":
        assert receipt["uncertain"] == 1 and outcome == "external_outcome_unknown"
    elif case == "approved":
        assert receipt["confirmed"] == 1 and released
