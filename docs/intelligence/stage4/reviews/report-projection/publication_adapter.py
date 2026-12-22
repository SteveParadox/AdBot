"""Inspect owner views after a committed synthetic report and one isolated inconsistency."""
from collections import OrderedDict
from copy import deepcopy
import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app import realtime
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, Job, emit, transaction
from test_qualification_browser import perform, site  # noqa: F401
from test_report_handoff import TASK, _checkpoint


def perturb(job_id, event):
    with transaction() as session:
        job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
        state, memory, result = deepcopy(job.execution_state), deepcopy(task.memory), deepcopy(task.result)
        receipt = state["objective_outcome"]
        assert job.status == "completed" and receipt["outcome"] == "verified_complete"
        assert receipt["verified_count"] == receipt["required_count"] == 2
        assert result["verification"]["complete"] and len(result["report"]["drafts"]) == 2
        if event == "lost":
            state.pop("objective_outcome")
        elif event == "negative":
            receipt.update(outcome="failed", verified_count=0, missing=["verification"])
        elif event == "changed_limit":
            receipt["required_count"] = 3
        elif event == "shortfall":
            receipt["verified_count"] = 1
        elif event == "open_gap":
            receipt["missing"] = ["source_binding"]
        elif event == "field":
            result["structured_records"][0]["fields"]["Specialty"] = "Other"
        elif event == "digest":
            memory.pop("completion_digest")
        elif event == "uncertain":
            state["uncertain_effect"] = True
        elif event == "withdrawn":
            job.status = "failed"
        else:
            assert event == "control"
        job.execution_state, task.memory, task.result = state, memory, result
        latest = session.scalar(select(AgentStep).where(AgentStep.job_id == job_id, AgentStep.number == 2))
        emit(session, job_id, "agent_action_completed", "Synthetic report read", step_id=latest.id)
        return job.owner


def view(task, steps):
    result = task.get("result") or {}
    execution = task["execution"]
    assessment = execution["assessment"]
    history = next(s["outcome"] for s in steps if s.get("decision", {}).get("decision") == "COMPLETE")
    return {
        "rows": len(result.get("structured_records", [])),
        "drafts": len((result.get("report") or {}).get("drafts", [])),
        "verified": (result.get("verification") or {}).get("complete") is True,
        "coverage": execution.get("coverage_verified"),
        "assessment": assessment.get("outcome"),
        "effective_receipt": (assessment.get("objective_outcome") or {}).get("outcome"),
        "record_review": (assessment.get("record_review") or {}).get("outcome"),
        "raw_receipt": (task["execution_state"].get("objective_outcome") or {}).get("outcome"),
        "step_rows": len(history.get("structured_records", [])),
        "step_drafts": len((history.get("report") or {}).get("drafts", [])),
        "step_verified": (history.get("verification") or {}).get("complete") is True,
    }


@pytest.mark.parametrize("item", json.loads(Path("requests.json").read_text()), ids=lambda x: x["id"])
async def test_after_commit(client, site, item, monkeypatch):  # noqa: F811
    monkeypatch.setattr(realtime, "_batches", OrderedDict())

    async def proposal(runner):
        await _checkpoint(runner, enough=True)

    monkeypatch.setattr(AgentRunner, "run", proposal)
    task = await perform(client, site, TASK)
    assert task["result"]["verification"]["complete"] and task["status"] == "completed"
    owner = perturb(task["id"], item["id"])
    path = "/api/agent/tasks/" + task["id"]
    current = client.get(path)
    steps = client.get(path + "/steps?newest_first=true&limit=1")
    assert current.status_code == steps.status_code == 200
    events, _ = realtime.read_batch(owner, 0, 0)
    pushed = next(event["resource"] for event in events if event.get("resource"))
    api = view(current.json(), steps.json()["items"])
    live = view(pushed["task"], pushed["steps"])
    receipt = (pushed["job"]["execution_state"].get("objective_outcome") or {}).get("outcome")
    with Path("raw.jsonl").open("a") as file:
        print(json.dumps({"id": item["id"], "api": api, "same_live": api == live,
                          "live_job_receipt": receipt, **({"live": live} if api != live else {})}), file=file)
