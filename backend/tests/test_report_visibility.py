"""Owner views after publication. Inputs are durable worker outputs, including partials."""
# ruff: noqa: F401, F811
from collections import OrderedDict
from copy import deepcopy

import pytest
from sqlalchemy import event

from app import realtime
from app.agent.claim_review import completion_digest
from app.agent.runner import AgentRunner
from app.db import AgentTask, Job, engine, transaction
from conftest import OTHER_AUTH
import test_report_handoff as fixtures
from test_qualification_browser import perform, site
from test_report_handoff import TASK, _checkpoint


async def _publish(client, site, monkeypatch, enough):
    async def run(runner):
        await _checkpoint(runner, enough)
        if not enough:
            raise RuntimeError("No more rows are available")

    monkeypatch.setattr(AgentRunner, "run", run)
    task = await perform(client, site, TASK)
    assert task["status"] == ("completed" if enough else "failed")
    assert len(task["result"]["structured_records"]) == (2 if enough else 1)
    return task["id"]


@pytest.mark.parametrize("historical", [False, True])
@pytest.mark.parametrize("enough", [True, False])
async def test_every_owner_view_requires_the_same_published_result(client, site, monkeypatch, enough, historical):
    identifier = await _publish(client, site, monkeypatch, enough)
    with transaction() as session:
        source = session.get(AgentTask, identifier)
        job = session.get(Job, identifier)
        clean = (source.result, source.memory, job.execution_state, job.status)
        assert len(job.execution_state["report_receipt_digest"]) == 64
        owner = job.owner
    jobs, tasks = "/api/jobs/", "/api/agent/tasks/"
    for base in (jobs, tasks):
        assert client.get(base + identifier, headers=OTHER_AUTH).status_code == 404
        assert not client.get(base[:-1], headers=OTHER_AUTH).json()["items"]

    def compare(mutation):
        result, memory, state, status = deepcopy(clean)
        if historical:
            state.pop("report_receipt_digest", None)
        receipt = state["objective_outcome"]
        if mutation == "receipt":
            state.pop("objective_outcome")
        elif mutation == "negative":
            receipt["outcome"] = "insufficient_evidence"
        elif mutation == "type":
            state["objective_outcome"] = ["placeholder"]
        elif mutation == "required":
            receipt["required_count"] += 1
        elif mutation == "count":
            receipt["verified_count"] = True
        elif mutation == "missing":
            receipt["missing"] = ["review"] if enough else []
        elif mutation == "effect":
            state["uncertain_effect"] = True
        elif mutation == "result":
            result["structured_records"][0]["fields"]["Bays"] = "99"
        elif mutation == "capture":
            memory["report_capture"][0]["rows"][0]["Bays"] = "99"
        elif mutation == "verification":
            result["verification"] = ["unknown"]
        elif mutation == "digest":
            if enough:
                memory["completion_digest"] = ["unknown"]
            else:
                memory["research_partial"]["report"]["drafts"] = [{"body": "unpublished"}]
        elif mutation == "status":
            status = "cancelled"
        elif mutation == "receipt_fields":
            state["objective_outcome"] = {"outcome": receipt["outcome"], "verified_count": receipt["verified_count"]}
        elif mutation == "capture_binding":
            memory.pop("capture_receipts")
        elif mutation == "paired":
            if enough:
                result["report"]["drafts"][0]["body"] = "Changed after publication"
                memory["completion_digest"] = completion_digest(result)
            else:
                result["report"]["drafts"] = [{"body": "Added after publication"}]
                memory["research_partial"] = deepcopy(result)
        elif mutation == "checksum":
            state["report_receipt_digest"] = ["damaged"]
        with transaction() as session:
            task = session.get(AgentTask, identifier)
            task.memory, task.result = memory, result
            job = session.get(Job, identifier)
            job.execution_state, job.status = state, status
        monkeypatch.setattr(realtime, "_batches", OrderedDict())
        messages, _ = realtime.read_batch(owner, 0, 0)
        realtime_task = next(row["resource"] for row in messages if row.get("resource"))
        observations = [
            client.get(tasks + identifier).json(), client.get(tasks[:-1]).json()["items"][0], realtime_task["task"],
        ]
        summaries = [
            client.get(jobs + identifier).json(), client.get(jobs[:-1]).json()["items"][0], realtime_task["job"],
            client.post(jobs + identifier + "/cancel").json(),
        ]
        current = observations[0]["execution"]["assessment"]["objective_outcome"]
        for item in [*summaries, *observations]:
            assert item["status"] == status
            assert item["execution_state"]["objective_outcome"] == current
            assert "report_receipt_digest" not in item["execution_state"]
        if mutation:
            assert current["outcome"] in {"external_outcome_unknown", "unresolved"}
            assert current["verified_count"] == 0 and current["missing"]
        else:
            assert current == receipt
        for item in observations:
            assessment = item["execution"]["assessment"]
            assert assessment["objective_outcome"] == current
            assert item["execution"]["coverage_verified"] is (enough and not mutation)
            if mutation:
                assert not item["result"] and not assessment.get("record_review")
                assert not item.get("memory", {}).get("research_partial")
                assert not item.get("memory", {}).get("evidence")
                assert item["execution"]["verified_evidence_count"] == 0
            else:
                assert item["result"] == result
        for step in [*client.get(tasks + identifier + "/steps").json()["items"], *realtime_task["steps"]]:
            if step["decision"].get("decision") == "COMPLETE":
                assert ("report" in step["outcome"]) is (enough and not mutation)

    if not historical:
        compare("checksum")
    for mutation in ("receipt", "negative", "type", "required", "count", "missing", "effect", "result", "capture",
                     "verification", "digest", "status", "receipt_fields", "capture_binding", "paired", None):
        try:
            compare(mutation)
        except AssertionError as exc:
            raise AssertionError(f"Inconsistent view for {mutation or 'intact control'}") from exc


async def test_report_projection_does_not_query_once_per_job(client, site, monkeypatch):
    identifier = await _publish(client, site, monkeypatch, True)
    await _publish(client, site, monkeypatch, False)
    queries = []

    def count(connection, cursor, statement, parameters, context, executemany):
        if (statement.strip().upper().startswith("SELECT")
                and any(name in statement for name in ("automation_jobs", "discovered_links", "agent_tasks"))):
            queries.append(True)

    event.listen(engine, "before_cursor_execute", count)
    try:
        page = client.get("/api/jobs").json()
        assert page["total"] == 2 and len(queries) == 2
        queries.clear()
        assert client.get(f"/api/jobs/{identifier}").status_code == 200
        assert len(queries) == 2
    finally:
        event.remove(engine, "before_cursor_execute", count)


async def test_no_match_keeps_verified_zero_and_the_conflict_explanation(client, site, monkeypatch):
    table = fixtures.table

    def disputed(rows, *args, **kwargs):
        rows = [(*values[:-1], "info@shared.example.org") for values in rows]
        return table(rows, *args, **kwargs)

    async def run(runner):
        await _checkpoint(runner, False)
        raise RuntimeError("No more rows are available")

    monkeypatch.setattr(fixtures, "table", disputed)
    monkeypatch.setattr(AgentRunner, "run", run)
    result = await perform(client, site, TASK)
    receipt = result["execution"]["assessment"]["objective_outcome"]
    assert receipt["outcome"] == "insufficient_evidence" and receipt["verified_count"] == 0
    assert result["result"]["structured_records"] == [] and result["result"]["partial"] is True
    assert result["result"]["report"]["drafts"] == []
    assert result["result"]["report"]["disputed"] == 2
