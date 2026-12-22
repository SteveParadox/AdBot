"""Observe when the worker records a checksum and whether the public views ever expose it."""
from collections import OrderedDict
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app import realtime
from app.agent import report_views
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, Job, transaction
from test_qualification_browser import perform, site  # noqa: F401
from test_report_handoff import TASK, _checkpoint

MARKER = "report_receipt_digest"


def public(client, identifier, owner, patch):
    def read(path):
        response = client.get(path)
        assert response.status_code == 200
        return response.json()

    task, job = "/api/agent/tasks", "/api/jobs"
    detail = read(task + "/" + identifier)
    pages = [detail, read(job + "/" + identifier), read(task)["items"][0], read(job)["items"][0]]
    patch.setattr(realtime, "_batches", OrderedDict())
    events, _ = realtime.read_batch(owner, 0, 0)
    live = next(event["resource"] for event in events if event.get("resource"))
    pages.extend([live["job"], live["task"]])
    result = detail.get("result") or {}
    receipt = detail["execution"]["assessment"]["objective_outcome"]
    return {"rows": len(result.get("structured_records", [])), "count": receipt["verified_count"],
            "drafts": len((result.get("report") or {}).get("drafts", [])), "outcome": receipt["outcome"],
            "status": detail["status"], "marker_visible": any(MARKER in json.dumps(data) for data in pages),
            "agree": all(data["execution_state"].get("objective_outcome") == receipt for data in pages)}


@pytest.mark.parametrize("item", json.loads(Path("requests.json").read_text()), ids=lambda x: x["id"])
async def test_binding_order(client, site, item, monkeypatch):  # noqa: F811
    original = report_views.receipt_digest
    trace = []

    def stamp(job, task):
        receipt = job.execution_state.get("objective_outcome") or {}
        trace.append({"status": job.status, "outcome": receipt.get("outcome"), "count": receipt.get("verified_count"),
                      "rows": len((task.result or {}).get("structured_records", []))})
        return original(job, task)

    async def propose(runner):
        key = await _checkpoint(runner, enough=item["id"] != "partial")
        with transaction() as session:
            job = session.get(Job, runner.id)
            # Simulate a stale cache entry left on the previous worker attempt.
            job.execution_state = {**job.execution_state, MARKER: "-" * 64}
            if item["id"] == "lost_source":
                session.get(AgentStep, key).status = "failed"
        if item["id"] == "invalid_result":
            runner.verified_result = {**runner.verified_result, "structured_records": []}
        if item["id"] == "partial":
            raise RuntimeError("Fixture shortfall")

    monkeypatch.setattr(report_views, "receipt_digest", stamp)
    monkeypatch.setattr(AgentRunner, "run", propose)
    identifier = (await perform(client, site, TASK))["id"]
    with transaction() as session:
        job = session.get(Job, identifier)
        owner, clean = job.owner, deepcopy(job.execution_state)
        minted = bool(clean.get(MARKER)) and clean[MARKER] != "-" * 64
    snapshots = {"current": public(client, identifier, owner, monkeypatch)}
    if item["id"] in {"full", "partial"}:
        for mode in ("stale", "legacy", "legacy_damaged"):
            with transaction() as session:
                job = session.get(Job, identifier)
                task = session.get(AgentTask, identifier)
                state = deepcopy(clean)
                if mode == "stale":
                    state[MARKER] = "-" * 64
                else:
                    state.pop(MARKER)
                if mode == "legacy_damaged":
                    memory = deepcopy(task.memory)
                    memory.pop("capture_receipts")
                    task.memory = memory
                job.execution_state = state
            snapshots[mode] = public(client, identifier, owner, monkeypatch)
    with Path("raw.jsonl").open("a") as file:
        print(json.dumps({"id": item["id"], "calls": trace, "issued": minted, "views": snapshots}), file=file)
