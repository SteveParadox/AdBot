"""Read current owner summaries on two fixture reports. No grading logic or expected data."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from sqlalchemy.orm.attributes import flag_modified

from app.agent.runner import AgentRunner
from app.db import AgentTask, Job, transaction
from test_qualification_browser import perform, site  # noqa: F401
from test_report_handoff import TASK, _checkpoint


def restore(identifier, pristine, event):
    result, memory, state, objective, options = deepcopy(pristine)
    if event == "projected_value":
        result["structured_records"][0]["fields"]["Specialty"] = "Other"
    elif event == "no_binding":
        memory.pop("capture_receipts")
    elif event == "working_quote":
        memory["evidence"][0]["quote"] = "Other"
    elif event == "observed_value":
        memory["report_capture"][0]["rows"][0]["Specialty"] = "Other"
    elif event == "objective":
        objective = objective.replace("2 depots", "3 depots")
        assert objective != pristine[3]
    elif event == "extra_requirement":
        options["success_criteria"] = [*options["success_criteria"], "Require country to be provided."]
    elif event == "reviewed_total":
        memory["quantity_review"]["verified_count"] += 1
    elif event == "no_capture":
        memory.pop("report_capture")
    elif event == "boolean_count":
        state["objective_outcome"]["verified_count"] = True
    elif event == "unconfirmed_effect":
        state["uncertain_effect"] = True
    elif event == "extra_draft":
        result["report"]["drafts"].append({"status": "draft", "body": "Other"})
    elif event == "reported_quote":
        result["evidence"][0]["quote"] = "Other"
    elif event == "lost_seal":
        if result["partial"]:
            memory.pop("research_partial")
        else:
            memory.pop("completion_digest")
    elif event not in {"initial", "restored"}:
        raise AssertionError("unknown event")
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        task.result, task.memory, task.objective, task.options = result, memory, objective, options
        job = session.get(Job, identifier)
        job.execution_state = state
        # JSON true differs from 1 even though the corresponding Python values compare equal.
        flag_modified(job, "execution_state")
    if event == "boolean_count":
        with transaction() as session:
            assert session.get(Job, identifier).execution_state["objective_outcome"]["verified_count"] is True


def snapshots(client, identifier):
    def read(url):
        response = client.get(url)
        assert response.status_code == 200
        return response.json()

    job_uri, task_uri = "/api/jobs", "/api/agent/tasks"
    task, listing = read(task_uri + "/" + identifier), read(task_uri + "?limit=2")
    job, recent = read(job_uri + "/" + identifier), read(job_uri + "?limit=2")
    task_item = next(t for t in listing["items"] if t["id"] == identifier)
    job_item = next(t for t in recent["items"] if t["id"] == identifier)
    steps = read(task_uri + "/" + identifier + "/steps")["items"]
    receipt = task["execution"]["assessment"]["objective_outcome"]
    members = (task, task_item, job, job_item)
    result = task.get("result") or {}
    last = [s["outcome"] for s in steps if s.get("decision", {}).get("decision") == "COMPLETE"]
    return {
        "same_receipt": all(t["execution_state"]["objective_outcome"] == receipt for t in members),
        "same_result": task.get("result") == task_item.get("result"),
        "outcome": receipt["outcome"], "count": receipt["verified_count"],
        "rows": len(result.get("structured_records", [])),
        "drafts": len((result.get("report") or {}).get("drafts", [])),
        "verified": bool((result.get("verification") or {}).get("complete")),
        "quoted": len(result.get("evidence", [])),
        "step_rows": sum(len(x.get("structured_records", [])) for x in last),
        "step_drafts": sum(len((x.get("report") or {}).get("drafts", [])) for x in last),
        "raw_partial": bool(task["memory"].get("research_partial")),
    }


@pytest.mark.parametrize("item", json.loads(Path("requests.json").read_text()), ids=lambda x: x["id"])
async def test_summaries(client, site, item, monkeypatch):  # noqa: F811
    enough = item["id"] == "full"

    async def fixture(runner):
        await _checkpoint(runner, enough)
        if not enough:
            raise RuntimeError("No additional observations")

    monkeypatch.setattr(AgentRunner, "run", fixture)
    identifier = (await perform(client, site, TASK))["id"]
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        pristine = (task.result, task.memory, session.get(Job, identifier).execution_state,
                    task.objective, task.options)
    traces = {}
    for event in item["events"]:
        restore(identifier, pristine, event)
        traces[event] = snapshots(client, identifier)
    with Path("raw.jsonl").open("a") as file:
        print(json.dumps({"id": item["id"], "snapshots": traces}), file=file)
