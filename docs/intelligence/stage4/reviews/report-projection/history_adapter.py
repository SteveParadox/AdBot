"""Read owner-facing proposal surfaces before and after final publication."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app.agent.runner import AgentRunner
from app.db import AgentStep, transaction
from test_qualification_browser import perform, site  # noqa: F401
from test_report_handoff import TASK, _checkpoint

CASES = json.loads(Path("requests.json").read_text())


def read_projection(client, job_id):
    route = "/api/agent/tasks/" + job_id
    status, history = client.get(route), client.get(route + "/steps")
    assert status.status_code == history.status_code == 200
    output = status.json()
    steps = history.json()["items"]
    proposals = [r["outcome"] for r in steps if r.get("decision", {}).get("decision") == "COMPLETE"]
    result = output.get("result") or {}
    return {
        "job_status": output["status"], "result_rows": len(result.get("structured_records", [])),
        "result_drafts": len((result.get("report") or {}).get("drafts", [])),
        "result_verified": (result.get("verification") or {}).get("complete"),
        "steps": len(steps), "proposals": len(proposals),
        "step_rows": sum(len(x.get("structured_records", [])) for x in proposals),
        "step_drafts": sum(len((x.get("report") or {}).get("drafts", [])) for x in proposals),
        "step_quotes": sum(len(x.get("evidence", [])) for x in proposals),
        "step_verified": any((x.get("verification") or {}).get("complete") for x in proposals),
        "positive_memory": any(row.get("outcome") == "Verified result"
                               for row in output["memory"].get("recent_actions", [])),
    }


@pytest.mark.parametrize("item", CASES, ids=lambda x: x["id"])
async def test_projection(client, site, item, monkeypatch):  # noqa: F811
    during = []

    async def propose(runner):
        key = await _checkpoint(runner, enough=True)
        during.append(read_projection(client, runner.id))
        if item["event"] == "failed_source":
            with transaction() as session:
                session.get(AgentStep, key).status = "failed"
        elif item["event"] == "invalid_proposal":
            runner.verified_result = deepcopy(runner.verified_result)
            runner.verified_result["structured_records"] = []

    monkeypatch.setattr(AgentRunner, "run", propose)
    task = await perform(client, site, TASK)
    assert len(during) == 1
    finished = read_projection(client, task["id"])
    with Path("raw.jsonl").open("a") as file:
        print(json.dumps({"id": item["id"], "during": during[0], "terminal": finished}), file=file)
