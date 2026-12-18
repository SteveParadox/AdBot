"""Recheck download, original request, final clock and finite retry boundaries."""
from types import SimpleNamespace
import time

from fastapi.testclient import TestClient
import pytest

from app import jobs, worker
from app.agent import publication
from app.db import AutomationControl, Dataset, DatasetExport, Job, Session, Website, transaction
from app.extraction import exporter
from app.extraction.api import download
from audit_helpers import check, isolated, path_for, record, recover, results, seed  # noqa: F401
from conftest import OTHER_AUTH


@pytest.mark.parametrize("case", [
    "clean", "historical", "legacy", "size", "rows", "receipt", "request", "missing_hash", "checksum",
    "missing_ledger", "stale_open",
])
async def test_download(case, client, target, request):
    pair = seed(client, target)
    key = pair[0]
    await worker.execute(*pair)
    endpoint = f"/api/extraction/exports/{key}/download"
    before = client.get(endpoint)
    assert before.status_code == 200 and len(before.json()["records"]) == 1
    file = path_for(key)
    had_receipt = False
    with transaction() as session:
        job = session.get(Job, key)
        owner = job.owner
        had_receipt = bool(job.execution_state.get("export_receipt"))
        artifact = session.get(DatasetExport, key)
        if case == "historical":
            session.get(Dataset, artifact.dataset_id).version += 1
        elif case == "size":
            artifact.bytes += 1
        elif case == "rows":
            artifact.rows += 1
        elif case in {"receipt", "request"}:
            job.execution_state = {**job.execution_state, "export_" + case: "0" * 64}
        elif case == "missing_ledger":
            job.execution_state = {k: v for k, v in job.execution_state.items() if k != "export_receipt"}
        elif case in {"missing_hash", "legacy"}:
            artifact.options = {k: v for k, v in artifact.options.items() if k != "content_sha256"}
            if case == "legacy":
                job.execution_state = {k: v for k, v in job.execution_state.items()
                                       if k not in {"export_request", "export_receipt"}}

    if case in {"checksum", "missing_hash"}:
        file.write_bytes(b"?" * len(before.content))
    if case == "stale_open":
        # The response has been authorized. Simulate replacement of a path
        # after validation, before the HTTP framework consumes the response.
        ready = download(key, owner)
        replacement = file.with_name("replacement.tmp")
        replacement.write_bytes(b"!" * len(before.content))
        replacement.replace(file)
        local = TestClient(ready, raise_server_exceptions=False)
        try:
            after = local.get("/")
        finally:
            local.close()
    else:
        after = client.get(endpoint)
    other = client.get(endpoint, headers=OTHER_AUTH)
    same = after.status_code == 200 and after.content == before.content
    record(request, had_receipt=had_receipt, download=after.status_code, other=other.status_code,
           same_bytes=same, different_download=bool(after.is_success and not same))
    assert other.status_code == 404
    if case in {"clean", "historical", "legacy"}:
        assert same
    elif case == "stale_open":
        assert not after.is_success or same
    else:
        assert not after.is_success


@pytest.mark.parametrize("change", ["format", "columns"])
async def test_submitted_selection(change, client, target, request):
    pair = seed(client, target)
    key = pair[0]
    with transaction() as session:
        artifact = session.get(DatasetExport, key)
        if change == "columns":
            artifact.options = {**artifact.options, "columns": ["price"]}
        else:
            artifact.format = "csv"
    await worker.execute(*pair)
    with Session() as session:
        state = session.get(Job, key).status
    download_status = client.get(f"/api/extraction/exports/{key}/download").status_code
    record(request, state=state, download=download_status)
    assert state != "completed" and download_status != 200


@pytest.mark.parametrize("case", ["before", "after", "cancel", "stop", "disabled"])
async def test_final_decision(case, client, target, request, monkeypatch):
    pair = seed(client, target)
    key = pair[0]
    with transaction() as session:
        job = session.get(Job, key)
        limit = job.snapshot["configuration"]["max_duration_seconds"]
        job.started_at = time.time() - limit + 10
        edge = job.started_at + limit
        assert job.lease_until > edge + 1
    original = exporter.ExportRunner.run
    calls = []

    async def generated(runner):
        await original(runner)
        calls.append(True)
        if case in {"before", "after"}:
            instant = edge + (.1 if case == "after" else -.1)
            monkeypatch.setattr(publication, "time", SimpleNamespace(time=lambda: instant))
        elif case == "cancel":
            assert client.post(f"/api/jobs/{key}/cancel").is_success
        else:
            policy = {"disabled": ["export"]} if case == "disabled" else {"emergency_stop": True}
            with transaction() as session:
                session.merge(AutomationControl(id=1, policy=policy))

    monkeypatch.setattr(exporter.ExportRunner, "run", generated)
    await worker.execute(*pair)
    result = results(client, key)
    result["generated"] = len(calls)
    record(request, **result)
    assert result["generated"] == 1
    expected = {"before": "completed", "after": "failed"}.get(case, "cancelled")
    check(result, expected)


@pytest.mark.parametrize("changed", [True, False])
async def test_reassigned_recovery(changed, client, target, request):
    pair = seed(client, target)
    key = pair[0]
    exporter.export(*pair)
    pair = recover(pair)
    if changed:
        with transaction() as session:
            session.get(Website, session.get(Job, key).website_id).owner = "unassociated"
    outcomes = []
    for _ in range(7):
        await worker.execute(*pair)
        current = results(client, key)
        outcomes.append((current["state"], current["download"]))
        jobs.recover_expired()
        pair = jobs.claim()
        if not pair:
            break
        assert pair[0] == key
    result = results(client, key)
    result["attempts"] = outcomes
    record(request, **result)
    check(result, "failed" if changed else "completed")
    assert not changed or all(status != 200 for _, status in outcomes)
