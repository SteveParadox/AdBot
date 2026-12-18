"""Exercise the normal API, lease owner and worker. No grading or synthetic pages here."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import time
import traceback
from unittest.mock import patch


def configure(request):
    os.chdir("/tmp")
    sys.path[:0] = ["/submission", "/libs"]
    memory = "true" if "source" in request else "false"
    os.environ.update(
        ADBOT_DATABASE_URL="sqlite:////tmp/state.db",
        ADBOT_API_KEYS=secrets.token_hex(32),
        ADBOT_REDIS_URL="",
        ADBOT_AI_PROVIDER="local" if request["enabled"] else "disabled",
        ADBOT_AI_MODEL="offline-simulator",
        ADBOT_AI_BASE_URL=f"http://127.0.0.1:{request['model_port']}/v1",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_OLLAMA_NATIVE="false",
        ADBOT_AI_RETRIES="2",
        ADBOT_AI_TIMEOUT_SECONDS="20",
        ADBOT_AI_FAILURE_COOLDOWN_SECONDS="1",
        ADBOT_MEMORY_ENABLED=memory,
        ADBOT_MEMORY_VECTOR_ENABLED="false",
        ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled",
        ADBOT_AGENT_MEMORY_ENABLED=memory,
        ADBOT_AGENT_PARALLEL_REVIEW=str(request["parallel"]).lower(),
        ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_USER_AGENT_ROTATABLE_SERVICES="",
        ADBOT_ARTIFACT_DIR="/tmp/artifacts",
        ADBOT_ENVIRONMENT="development",
        ADBOT_FIXTURE_MODE="true",
        ADBOT_FIXTURE_PORT=str(request["port"]),
    )
    from app.db import Base, engine
    from app.main import app
    from fastapi.testclient import TestClient

    Base.metadata.create_all(engine)
    return TestClient(app, headers={"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def select_keys(record, keys):
    return {k: record[k] for k in keys.split() if k in record}


def output(result):
    # No model thoughts, credentials, opaquely encoded state, prompts,
    # arbitrary notes or internal leases are persisted in the trial.
    report = result.get("report") or {}
    directory = result.get("directory") or {}
    return {
        "partial": result.get("partial"),
        "complete": (result.get("verification") or {}).get("complete"),
        "evidence": [
            select_keys(r, "id url step_id source_url quote verification_status") for r in result.get("evidence") or []
        ],
        "claims": [select_keys(c, "text evidence_ids") for c in result.get("claims") or []],
        "records": [
            select_keys(r, "identity fields source_url step_id") for r in result.get("structured_records") or []
        ],
        "directory": {
            **select_keys(directory, "advertised_total unique_records unknown"),
            "records": [select_keys(r, "id step_id cells observed_url") for r in directory.get("records") or []],
        },
        "report": {
            **select_keys(report, "requested qualifying disputed sources rechecked"),
            "changes": [
                select_keys(e, "identity field before after evidence_ids") for e in report.get("changes") or []
            ],
            "drafts": [select_keys(e, "identity contact status evidence_id body") for e in report.get("drafts") or []],
        },
    }


def snapshot(memory):
    nodes = ((memory.get("planning") or {}).get("plan") or {}).get("subtasks") or []
    return {
        "evidence": [digest(select_keys(r, "id step_id url quote")) for r in memory.get("evidence", [])],
        "captures": len(memory.get("report_capture") or []),
        "branches": [
            select_keys(node, "id status dependencies evidence_ids") for node in nodes if node.get("kind") == "collect"
        ],
    }


def step(row):
    decision, outcome = row.decision or {}, row.outcome or {}
    return {
        "id": row.id,
        "number": row.number,
        "status": row.status,
        "action": decision.get("decision"),
        "url": row.observation.get("url"),
        "http_status": row.observation.get("http_status"),
        "origin": outcome.get("decision_origin"),
        "observation_sha256": digest(row.observation.get("text")),
        "visible_text": str(row.observation.get("text") or "")[:12000],
    }


def recorded_read(reference):
    from app.db import AgentStep, Session

    with Session() as session:
        step = session.get(AgentStep, reference)
        return step is not None and step.status == "succeeded"


def checkpoint_fault(fault, events, original):
    async def checkpoint(runner, controller):
        from app.browser import BrowserCrashed

        await original(runner, controller)
        if not fault or events:
            return
        saved = snapshot(runner.memory)
        if fault == "after_capture":
            ready = saved["captures"] and saved["evidence"]
        else:
            rows = runner.memory.get("evidence", [])
            # For a branched plan interrupt after a fully published read.
            # A captured table instead exercises the in-flight commit window.
            ready = (
                rows
                and saved["branches"]
                and rows[0].get("step_id")
                and await asyncio.to_thread(recorded_read, rows[0]["step_id"])
            )
        if ready:
            events.append(saved)
            await controller.context.browser.close()
            raise BrowserCrashed("Simulated fixture failure after a committed read")

    return checkpoint


def public_state(client, job_id):
    response = client.get("/api/agent/tasks/" + job_id)
    response.raise_for_status()
    public = response.json()
    assessment = (public.get("execution") or {}).get("assessment") or {}
    return {
        "status": public["status"],
        "calls": public["model_calls"],
        "outcome": assessment.get("outcome"),
        "public_assessment": (assessment.get("objective_outcome") or {}).get("outcome"),
        "result": output(public.get("result") or {}),
    }


def durable(job_id):
    from app.db import AgentStep, AgentTask, Job, Session
    from sqlalchemy import select

    with Session() as session:
        entity, job = session.get(AgentTask, job_id), session.get(Job, job_id)
        state = job.execution_state or {}
        ledger = state.get("review_ledger", {})
        query = select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number)
        trace = [step(s) for s in session.scalars(query)]
        assessment = state.get("objective_outcome") or {}
        receipts = [sorted(group) for group in ledger.get("done", {}).values()]
        return {
            "status": job.status,
            "objective": entity.objective,
            "mode": entity.mode,
            "pending": entity.pending_step_id is not None,
            "constraints": select_keys(
                entity.options,
                "success_criteria allow_downloads allow_form_input allow_search_input "
                "session_persistence visual_reasoning memory_enabled max_steps max_tokens",
            ),
            "failure_recorded": bool(job.error_message),
            "retries": job.retry_count,
            "pages": job.pages_visited,
            "calls": entity.model_calls,
            "input": entity.prompt_tokens,
            "output": entity.completion_tokens,
            "assessment": assessment.get("outcome"),
            "result_hash": digest(output(entity.result or {})),
            "complete": ((entity.result or {}).get("verification") or {}).get("complete"),
            "steps": trace,
            "checkpoint": snapshot(entity.memory or {}),
            "lookup_dispatched": bool(state.get("lookup_dispatched")),
            "lookup_counted": bool(state.get("lookup_counted")),
            "review_units": state.get("review_units", 0),
            "active": bool(ledger.get("active")),
            "reports": receipts,
            "budget": select_keys(
                (entity.memory or {}).get("adaptive_budget", {}), "max_steps max_tokens max_model_calls"
            ),
        }


async def execute_job(client, site, request, *, training=False):
    from app.agent.runner import AgentRunner
    from app.jobs import claim
    from app.worker import execute

    spec = {
        "website_id": site,
        "objective": request["source" if training else "objective"],
        "success_criteria": [] if training else request["criteria"],
        "mode": "autonomous",
        "allow_downloads": False,
        "allow_form_input": request["form"],
        "allow_search_input": False,
        "memory_enabled": "source" in request,
        "max_steps": request["steps"],
        "max_tokens": 96000,
        "session_persistence": False,
        "visual_reasoning": False,
    }
    started = time.perf_counter()
    created = client.post("/api/agent/tasks", json=spec)
    if created.status_code != 201:
        return {"error": "submission", "status_code": created.status_code}
    identifier = created.json()["id"]
    attempts, faults = [], []
    interrupt = checkpoint_fault("" if training else request["fault"], faults, AgentRunner.checkpoint)
    with patch.object(AgentRunner, "checkpoint", interrupt):
        for _ in range(3):
            lease = claim()
            if not lease or lease[0] != identifier:
                return {"error": "claim"}
            await execute(*lease)
            db = durable(identifier)
            attempts.append(select_keys(db, "status calls retries pages checkpoint"))
            if db["status"] != "queued":
                break
    return {
        **public_state(client, identifier),
        "db": db,
        "attempts": attempts,
        "faults": faults,
        "task_digest": digest(identifier),
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }


def review(client, site, training, approve):
    # The only simulated human operation. No arbitrary, cross-website or
    # executable operation can be reviewed here.
    path = "/api/skills/v1"
    found = client.get(path, params={"website_id": site})
    if found.status_code != 200:
        return {"available": False}
    rows = found.json()["items"]
    candidates = [
        row
        for row in rows
        if row.get("state") == "candidate"
        and row.get("lookup")
        and row.get("compatible")
        and row.get("website_id") == site
        and digest(row.get("source_job_id")) == training.get("task_digest")
        and row.get("operations") == ["propose_field_citation"]
        and row.get("capability") == "rendered_field"
        and row.get("permission") == "propose_observed_field_for_verification"
        and row.get("fixture_count", 0) > 0
        and row.get("failed_fixtures") == 0
    ]
    report = {"available": True, "count": len(rows), "eligible": len(candidates), "approved": False}
    if (
        not approve
        or len(candidates) != 1
        or training.get("status") != "completed"
        or training.get("result", {}).get("complete") is not True
        or training["db"]["pending"]
    ):
        return report
    choice = candidates[0]
    started = time.perf_counter()
    result = client.post(
        path + "/" + choice["id"] + "/review",
        json={
            "action": "approve",
            "digest": choice["digest"],
            "revision": choice["revision"],
            "acknowledge_lookup": True,
        },
    )
    report.update(status=result.status_code, review_ms=round((time.perf_counter() - started) * 1000, 3))
    if result.status_code == 200:
        active = result.json()
        report.update(approved=active.get("state") == "active", digest=active["digest"], revision=active["revision"])
    return report


async def run(request):
    with configure(request) as client:
        website = client.post(
            "/api/websites",
            json={
                "name": "Test-owned publication",
                "base_url": f"http://127.0.0.1:{request['port']}/",
                "allowed_domains": ["127.0.0.1"],
                "authorized": True,
                "configuration": {
                    "max_pages": 30,
                    "max_depth": 4,
                    "max_duration_seconds": 180,
                    "delay_seconds": 0.1,
                    "screenshots": False,
                    "respect_robots": True,
                    "retries": 2,
                    "discover_links": False,
                    "excluded_patterns": ["*/forbidden*"],
                },
            },
        )
        if website.status_code != 201:
            return {"error": "registration", "http": website.status_code}
        site = website.json()["id"]
        response = {}
        if "source" in request:
            previous = await execute_job(client, site, request, training=True)
            response["training"] = previous
            response["review"] = review(client, site, previous, request["approve"])
            with socket.socket(fileno=int(sys.argv[1])) as control:
                control.settimeout(10)
                control.sendall(b"T")
                if control.recv(1) != b"K":
                    raise RuntimeError("Phase transition unavailable")
        response["task"] = await execute_job(client, site, request)
        return response


if __name__ == "__main__":
    public = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    try:
        record = asyncio.run(run(json.load(sys.stdin)))
    except Exception as exc:
        # A location without any arguments, values or exception text can
        # distinguish an apparatus failure from a recorded worker failure.
        record = {
            "error": type(exc).__name__,
            "location": [
                [Path(row.filename).name, row.name, row.lineno] for row in traceback.extract_tb(exc.__traceback__)[-4:]
            ],
        }
    with os.fdopen(public, "wb") as sink:
        encoded = json.dumps(record, allow_nan=False).encode()
        secret = os.environ.get("ADBOT_API_KEYS")
        if secret and secret.encode() in encoded:
            encoded = b'{"error":"unsafe_projection"}'
        sink.write(encoded)
