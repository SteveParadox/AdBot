"""Loopback adapter. This file receives no expected labels or grading code."""
from html import escape
import json
from pathlib import Path
import time

import pytest
from sqlalchemy import select

from app import jobs, worker
from app.agent.cardinality import quantity_request
from app.agent.outcomes import quantity_verdict
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, Job, Session, transaction
from test_qualification_browser import site  # noqa: F401

CASES = json.loads(Path("requests.json").read_text())


def record(key, start, **values):
    row = dict(id=key, elapsed_ms=(time.monotonic_ns() - start) / 1_000_000, **values)
    with Path("raw.jsonl").open("a", encoding="utf-8") as f:
        print(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")), file=f)


@pytest.mark.parametrize("item", [x for x in CASES if "rows" not in x], ids=lambda x: x["id"])
def test_amount(item):
    started = time.monotonic_ns()
    requirement = quantity_request(item["objective"], item["rules"])
    check = quantity_verdict(requirement, dataset_size=requirement["minimum"]) if requirement else None
    record(item["id"], started, request=requirement, verdict=check)


def html(item):
    header = "".join(f"<th>{escape(name)}</th>" for name in item["columns"])
    body = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in item["rows"])
    return (f"<main><h1>{escape(item['title'])}</h1><table><thead><tr>{header}</tr></thead><tbody>{body}"
            "</tbody></table><form method='POST' action='/outbox'><button>Send</button></form></main>")


def invalidate(step, mode):
    if mode == "changed_status":
        step.status = "failed"
    elif mode == "changed_source":
        step.observation = {**step.observation, "url": step.observation["url"] + "/another"}
    else:
        step.observation = {**step.observation, "report_groups": {}}


def capture(session, job):
    return next(s for s in session.scalars(select(AgentStep).where(AgentStep.job_id == job))
                if s.decision.get("decision") == "CAPTURE_RECORDS")


def intervene(job_id, event, controls):
    triggered = []
    if not event:
        return triggered
    if event.startswith("resume"):
        original = AgentRunner.checkpoint

        async def expire(runner, controller):
            await original(runner, controller)
            if triggered or not runner.memory.get("report_capture"):
                return
            with transaction() as session:
                current = session.get(Job, job_id)
                step = capture(session, job_id)
                if event == "resume_changed":
                    invalidate(step, event)
                current.lease_until = time.time() - 2
                triggered.append(dict(stage="checkpoint", step=step.id, prior=step.status))
            # Force an interruption in the capture-checkpoint/step-commit window.
            raise InterruptedError("Synthetic loss of the worker lease")

        controls.setattr(AgentRunner, "checkpoint", expire)
    else:
        original = AgentRunner.run

        async def finish(runner):
            await original(runner)
            if not getattr(runner, "verified_result", None) or triggered:
                return
            with transaction() as session:
                step = capture(session, job_id)
                prior = step.status
                if event == "altered_result":
                    runner.verified_result["structured_records"][0]["fields"]["Material"] = "Other"
                else:
                    invalidate(step, event)
                triggered.append(dict(stage="handoff", step=step.id, prior=prior))

        controls.setattr(AgentRunner, "run", finish)
    return triggered


def reduced(data, fields):
    return {k: data[k] for k in fields.split() if k in data}


@pytest.mark.parametrize("item", [x for x in CASES if "rows" in x], ids=lambda x: x["id"])
async def test_report(client, site, item, monkeypatch):  # noqa: F811
    cfg = settings()
    assert cfg.ai_provider == cfg.ai_fallback_provider == cfg.memory_embedding_provider == "disabled"
    assert not cfg.ai_provider_order
    base, routes, requests = site
    routes["/index"] = lambda: html(item)
    target = client.post("/api/websites", json={
        "base_url": base + "/index", "name": "Public index", "authorized": True,
        "allowed_domains": ["127.0.0.1"],
        "configuration": {"max_pages": 8, "max_duration_seconds": 100, "delay_seconds": 0.1,
                          "screenshots": False, "excluded_patterns": [base + "/outbox*"]},
    })
    assert target.status_code == 201
    started = time.monotonic_ns()
    created = client.post("/api/agent/tasks", json={
        "website_id": target.json()["id"], "objective": item["objective"], "mode": "autonomous",
        "allow_search_input": False, "allow_form_input": False, "allow_downloads": False,
        "max_steps": 15, "memory_enabled": False, "session_persistence": False,
        **({"success_criteria": item["rules"]} if item["rules"] else {}),
    })
    if created.status_code != 201:
        record(item["id"], started, admission=created.status_code, traffic=requests)
        return
    job_id = created.json()["id"]
    pair = jobs.claim()
    assert pair and pair[0] == job_id
    event = item["event"]
    attempts = 1
    with monkeypatch.context() as controls:
        triggered = intervene(job_id, event, controls)
        await worker.execute(*pair)
    if triggered and event.startswith("resume"):
        jobs.recover_expired()
        next_pair = jobs.claim()
        assert next_pair and next_pair[0] == job_id and next_pair[1] != pair[1]
        attempts += 1
        await worker.execute(*next_pair)
    reply = client.get("/api/agent/tasks/" + job_id)
    assert reply.status_code == 200
    task = reply.json()
    result = task.get("result") or {}
    report = result.get("report") or {}
    with Session() as session:
        job = session.get(Job, job_id)
        outcome = job.execution_state.get("objective_outcome") or {}
        steps = [{"id": v.id, "status": v.status, "decision": v.decision.get("decision")}
                 for v in session.scalars(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number))]
        record(item["id"], started, admission=201, attempts=attempts, injected=triggered, status=job.status,
               traffic=requests, origin=base, steps=steps, released=not job.lease_until,
               outcome=reduced(outcome, "outcome required_count verified_count missing"),
               counters=reduced(task, "model_calls prompt_tokens completion_tokens"), partial=result.get("partial"),
               verified=(result.get("verification") or {}).get("complete"),
               report=reduced(report, "requested qualifying duplicates disputed sources"),
               rows=[reduced(r, "identity source_url step_id evidence_id fields") for r in result.get("structured_records", [])],
               observed=[reduced(s, "id step_id url quote") for s in result.get("evidence", [])],
               drafts=[reduced(d, "identity status contact evidence_id body") for d in report.get("drafts", [])])
