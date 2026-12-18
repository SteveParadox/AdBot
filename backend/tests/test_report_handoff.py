"""Worker publication after durable report steps change. No browser or model transport."""
# ruff: noqa: F401, F811
from copy import deepcopy
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent import reports
from app.agent.claim_review import completion_digest
from app.agent.outcomes import bind_capture
from app.agent.report_contract import compile_report
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, AutomationEvent, transaction
from test_qualification_browser import perform, site
from test_qualification_report import table


TASK = ("Find 2 depots in Coast with at least 4 bays. Include Depot, Region, Bays, Specialty and Public email. "
        "Cite the source for each depot. Draft a personalized email for each depot about Specialty. Never send.")


async def _checkpoint(runner, enough):
    url = runner.snapshot["base_url"]
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=url), tabs={}, active="main")
    runner.memory["execution_route"] = {"name": "report"}
    await runner.prepare_plan({"url": url, "title": "Logistics", "headings": []}, deterministic=True)
    spec = compile_report(runner.objective, runner.options)
    rows = [("Anchor", "Coast", "5", "Repair", "desk@anchor.example.org"),
            ("Crane", "Coast", "7" if enough else "2", "Fabrication", "hello@crane.example.org")]
    observer = SimpleNamespace(structural_groups={2: table(rows, spec.columns, label="Depots")})
    page = {"url": url, "http_status": 200, "record_groups": [{"id": 2}]}
    projections = reports.observe(spec, page, observer)
    decision = reports.propose(runner, spec, page, projections)
    with transaction() as session:
        step = AgentStep(job_id=runner.id, number=1, status="succeeded", observation=page,
                         decision=decision.model_dump(), outcome={"after_url": url})
        session.add(step)
        session.flush()
        key = step.id
    evidence, records = reports.capture(runner, spec, page, decision.capture, projections, key)
    bind_capture(runner.memory, evidence, records)
    reports.retain(spec, runner.memory)
    if enough:
        decision = reports.propose(runner, spec, page, projections)
        result = reports.complete(runner, spec, page)
        runner.memory["completion_digest"] = completion_digest(result)
        runner.verified_result = result
        with transaction() as session:
            session.add(AgentStep(job_id=runner.id, number=2, status="succeeded", observation=page,
                                  decision=decision.model_dump(), outcome=result))
    await runner.checkpoint(runner.controller)
    return key


@pytest.mark.parametrize("enough,mutation", [
    (True, None), (False, None),
    (True, "observation"), (False, "observation"),
    (True, "status"), (False, "status"), (True, "url"), (False, "url"),
    (True, "decision"), (False, "decision"), (True, "final"), (False, "partial"),
    (False, "removed"), (False, "field"), (False, "quote"), (False, "binding"),
])
async def test_final_transaction_rechecks_sources(client, site, monkeypatch, enough, mutation):
    changed = []

    async def run(runner):
        key = await _checkpoint(runner, enough)
        with transaction() as session:
            step = session.get(AgentStep, key)
            if mutation == "observation":
                step.observation = {**step.observation, "report_groups": {}}
            if mutation == "status":
                step.status = "failed"
            if mutation == "url":
                step.observation = {**step.observation, "url": site[0] + "/another"}
            if mutation == "decision":
                step.decision = {**step.decision, "capture": {}}
            if mutation == "final":
                last = session.scalar(select(AgentStep).where(AgentStep.job_id == runner.id, AgentStep.number == 2))
                last.outcome = {**last.outcome, "structured_records": []}
            if mutation in {"partial", "removed", "field", "quote", "binding"}:
                task = session.get(AgentTask, runner.id)
                memory = deepcopy(task.memory)
                partial = memory["research_partial"]
                if mutation == "partial":
                    partial["report"]["drafts"] = [{"status": "draft"}]
                if mutation == "removed":
                    memory.pop("report_capture")
                if mutation == "field":
                    partial["structured_records"][0]["fields"]["Bays"] = "50"
                if mutation == "quote":
                    partial["evidence"][0]["quote"] = "Other depot"
                if mutation == "binding":
                    memory.pop("capture_receipts")
                task.memory = memory
        changed.append(mutation)
        if not enough:
            raise RuntimeError("Fixture exhausted the available records")

    monkeypatch.setattr(AgentRunner, "run", run)
    saved = await perform(client, site, TASK)
    assert changed == [mutation], saved["error_message"]
    receipt = saved["execution"]["assessment"]["objective_outcome"]
    with transaction() as session:
        events = list(session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == saved["id"])))
    if mutation:
        assert "goal_verified" not in events
        assert saved["status"] == "failed" and receipt["verified_count"] == 0
        assert not saved.get("result") and not saved["memory"].get("research_partial")
        assert not saved["memory"].get("evidence")
        assert not saved["memory"].get("quantity_review", {}).get("ready")
    else:
        assert ("goal_verified" in events) is enough
        assert receipt["outcome"] == ("verified_complete" if enough else "verified_partial")
        assert receipt["verified_count"] == (2 if enough else 1)
        assert len(saved["result"]["report"]["drafts"]) == (2 if enough else 0)
