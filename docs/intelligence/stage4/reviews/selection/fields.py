"""Independent column answer probe at capture, verification and receipt recheck."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
import os
import json
from pathlib import Path

from app.agent.contracts import Decision, Verification
from app.agent.claim_review import completion_digest, publishable
from app.agent.deliverables import requested_outputs, missing_outputs
from app.agent.runner import AgentRunner
from app.config import settings
from app.jobs import claim
from test_agent import new_task
import pytest

TITLE = "Marsh routes"
ROWSET = {"id": 1, "kind": "list", "label": TITLE, "context": [], "observed_count": 2, "truncated": False}
LABELS = ("Code", "County")
ACTIONS = ("Report", "Return", "Show", "Provide", "Give", "Output")
MISSING = ("TBA", "unreported", "TBC", "no information", "not provided", "undisclosed", "not recorded",
           "unknown", "N/A", "unconfirmed")
VALID = ("West", "Marsh End")
CASES = [("command-" + v.lower(), v, "Kent") for v in ACTIONS]
CASES.extend(("omission-" + str(i), "Report", value) for i, value in enumerate(MISSING))
CASES.extend(("control-" + str(i), "Report", value) for i, value in enumerate(VALID))


def row(code, county):
    return {"segments": [dict(label="Code", value=code), dict(label="County", value=county)]}


@pytest.mark.parametrize("label,verb,cell", CASES, ids=[c[0] for c in CASES])
async def test_field_proof(client, target, monkeypatch, label, verb, cell):
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider", "local")
    monkeypatch.setattr(cfg, "ai_model", "mock-review")
    goal = f"{verb} Code and County for {TITLE}"
    new_task(client, target, objective=goal, memory_enabled=False, success_criteria=[goal])
    worker = AgentRunner(*claim())
    group = dict(ROWSET, records=[row("L1", "Surrey"), row("R2", cell)])
    url = target["base_url"]
    worker.controller = SimpleNamespace(page=SimpleNamespace(url=url),
                                        observer=SimpleNamespace(structural_groups={1: group}))
    page = {"url": url, "title": "Transfer register", "record_groups": [{"id": 1}], "http_status": 200}
    worker.memory["execution_route"] = {"name": "general"}
    worker.research_mode = False
    worker.checkpoint = AsyncMock()
    await worker.prepare_plan(page, deterministic=True)
    details = {"observation": "One register", "reason": "Preserve both columns",
               "expected_result": "Sourced rows", "confidence": .9}
    capture = {"identity": 1, "group": 1, "fields": [dict(name=k, position=i)
                                                     for i, k in enumerate(LABELS, 1)]}
    worker.capture_records(Decision(decision="CAPTURE_RECORDS", capture=capture, **details),
                           page, worker.controller, 4)
    await worker.prepare_plan(page, deterministic=True)

    async def optimistic(kind, payload, schema):
        assert kind == "verify"
        return Verification(complete=True, explanation="Observed rows", checks=[
            dict(criterion=criterion, met=True, evidence_ids=["capture-4"])
            for criterion in payload["success_criteria"]
        ])

    worker.ask_model = optimistic
    proposed = Decision(decision="COMPLETE", **details,
                        claims=[dict(text="Observed rows for " + TITLE, evidence_ids=["capture-4"])])
    verdict = {"label": label, "cell": cell, "question": goal, "fields": sorted(requested_outputs(goal).fields)}
    try:
        result = await worker.complete(proposed)
    except ValueError as error:
        assert "Goal verification incomplete" in str(error)
        verdict.update(completed=False, admitted=False, error=str(error)[:180])
    else:
        worker.memory["completion_digest"] = completion_digest(result)
        issues = missing_outputs(goal, [goal], result, worker.memory)
        verdict.update(completed=result["verification"]["complete"], missing=issues,
                       admitted=publishable(result, worker.memory, require_receipt=True) and not issues)
    with (Path(os.environ["SELECTION_ARCHIVE"]) / (label + ".json")).open("x") as f:
        print(json.dumps(verdict, sort_keys=True), file=f)
