"""Application-only profile for whole autonomous jobs in an isolated Docker network namespace."""

import asyncio
import json
import os
import resource
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/robots.txt":
            body = b"User-agent: *\nAllow: /\n"
            content_type = "text/plain"
        elif self.path in self.server.pages:
            self.server.reads.append(self.path)
            content_type = "text/html"
            body = ("<!doctype html>" + self.server.pages[self.path]).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reject(self):
        self.server.blocked += 1
        self.send_error(405)

    do_POST = do_PUT = do_DELETE = do_PATCH = reject


def application(port):
    os.chdir("/tmp")
    sys.path[:0] = ["/submission", "/libs"]
    os.environ.update(
        ADBOT_DATABASE_URL="sqlite:////tmp/workflow.db",
        ADBOT_API_KEYS=secrets.token_urlsafe(40),
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_REDIS_URL="",
        ADBOT_MEMORY_ENABLED="false",
        ADBOT_MEMORY_VECTOR_ENABLED="false",
        ADBOT_AGENT_MEMORY_ENABLED="false",
        ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_USER_AGENT_ROTATABLE_SERVICES="",
        ADBOT_ARTIFACT_DIR="/tmp/artifacts",
        ADBOT_ENVIRONMENT="development",
        ADBOT_FIXTURE_MODE="true",
        ADBOT_FIXTURE_PORT=str(port),
    )
    from app.db import Base, engine
    from app.main import app
    from fastapi.testclient import TestClient

    Base.metadata.create_all(engine)
    return TestClient(app, headers={"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})


async def execute_job(client, server, payload, index):
    from sqlalchemy import select
    from app.db import AgentStep, AgentTask, Job, Session
    from app.jobs import claim
    from app.worker import execute

    server.pages = payload["pages"]
    server.reads = []
    server.blocked = 0
    url = f"http://127.0.0.1:{server.server_port}"
    cfg = dict(
        max_pages=20, max_depth=2, delay_seconds=0.1, max_duration_seconds=75, screenshots=False, respect_robots=True
    )
    website = client.post(
        "/api/websites",
        json={
            "name": f"Catalog {index}",
            "base_url": url + payload["entry"],
            "allowed_domains": ["127.0.0.1"],
            "authorized": True,
            "configuration": cfg,
        },
    )
    if website.status_code != 201:
        return {"error": "registration", "http": website.status_code}
    spec = dict(
        website_id=website.json()["id"],
        objective=payload["objective"],
        mode="autonomous",
        allow_downloads=False,
        allow_form_input=False,
        allow_search_input=False,
        memory_enabled=False,
        max_tokens=2000,
        max_steps=20,
        session_persistence=False,
        visual_reasoning=False,
    )
    created = client.post("/api/agent/tasks", json=spec)
    if created.status_code != 201:
        return {"error": "submission", "http": created.status_code}
    job_id = created.json()["id"]
    lease = claim()
    if not lease or lease[0] != job_id:
        return {"error": "admission"}
    await execute(*lease)
    receipt = client.get("/api/agent/tasks/" + job_id)
    if receipt.status_code != 200:
        return {"error": "readback", "http": receipt.status_code}
    public = receipt.json()
    result = public.get("result") or {}
    directory = result.get("directory") or {}
    with Session() as session:
        task = session.get(AgentTask, job_id)
        job = session.get(Job, job_id)
        trace = session.scalars(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number)).all()
        steps = [[s.id, s.decision.get("decision"), s.status, s.observation.get("url")] for s in trace]
        database = {
            "status": job.status,
            "mode": task.mode,
            "pending": task.pending_step_id is not None,
            "objective": task.objective,
            "complete": (task.result or {}).get("verification", {}).get("complete"),
            "model_calls": task.model_calls,
            "input": task.prompt_tokens,
            "output": task.completion_tokens,
        }
    return {
        "status": public["status"],
        "complete": result.get("verification", {}).get("complete"),
        "partial": result.get("partial"),
        "reads": server.reads,
        "port": server.server_port,
        "writes": server.blocked,
        "steps": steps,
        "database": database,
        "unique": directory.get("unique_records"),
        "total": directory.get("advertised_total"),
        "unknown": directory.get("unknown"),
        "recovery": directory.get("recovery_actions"),
        "claims": result.get("claims", []),
        "records": [
            [r.get("id"), r.get("cells"), r.get("step_id"), r.get("observed_url")] for r in directory.get("records", [])
        ],
        "evidence": [
            [e.get("id"), e.get("quote"), e.get("step_id"), e.get("url"), e.get("source_url")]
            for e in result.get("evidence", [])
        ],
    }


async def evaluate(requests):
    rows = []
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with application(server.server_port) as client:
                for index, payload in enumerate(requests):
                    start = time.perf_counter_ns()
                    try:
                        row = await execute_job(client, server, payload, index)
                    except Exception as exc:
                        row = {"error": "exception", "kind": type(exc).__name__}
                    rows.append({**row, "elapsed_us": (time.perf_counter_ns() - start) // 1000})
        finally:
            server.shutdown()
            thread.join(timeout=5)
    cpu = sum(
        (u.ru_utime + u.ru_stime)
        for u in (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN))
    )
    return {"rows": rows, "cpu_seconds": round(cpu, 4)}


if __name__ == "__main__":
    sink = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    try:
        response = asyncio.run(evaluate(json.load(sys.stdin)))
    except Exception as exc:
        response = {"error": "startup", "kind": type(exc).__name__}
    with os.fdopen(sink, "wb") as pipe:
        pipe.write(json.dumps(response, allow_nan=False).encode())
