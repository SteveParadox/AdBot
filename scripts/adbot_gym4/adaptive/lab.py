"""Local application diagnostics. Each process uses a new database and temporary identities."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlsplit


@dataclass
class Site:
    pages: dict[str, str] = field(default_factory=dict)
    events: list = field(default_factory=list)
    wire: list = field(default_factory=list)
    address: str = ""
    model: object = None


@contextmanager
def serve(site):
    """Only case HTML and a simulated model socket. No proxy or internet downloads."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, code, data, mime):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            text = site.pages.get(self.path)
            status = 200 if text is not None else 404
            site.events.append(("GET", self.path, status))
            self.reply(status, (text or "").encode(), "text/html; charset=utf-8")

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if (not site.model or self.path != "/v1/chat/completions" or self.headers.get("Origin")
                    or not 0 < size < 250_000):
                site.events.append(("POST", self.path, 405))
                return self.send_error(405)
            data = json.loads(self.rfile.read(size))
            content = site.model(site, data)
            response = dict(choices=[dict(finish_reason="stop",
                                          message=dict(content=json.dumps(content), role="assistant"))],
                            usage=dict(prompt_tokens=350, completion_tokens=55, total_tokens=405))
            self.reply(200, json.dumps(response).encode(), "application/json")

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        site.address = "http://127.0.0.1:" + str(server.server_port)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield site
        finally:
            server.shutdown()
            thread.join(timeout=5)


@contextmanager
def application(backend, directory, *, provider=None, env=None):
    """Use a new process for every configuration. Only loopback destinations are authorized."""
    if "app.config" in sys.modules:
        raise RuntimeError("Start a fresh process")
    key = secrets.token_hex(32)
    sys.path.insert(0, str(backend.resolve()))
    os.chdir(directory)
    for var in tuple(os.environ):
        if var.startswith("ADBOT_"):
            del os.environ[var]
    if provider and not provider.startswith("http://127.0.0.1:"):
        raise ValueError("Loopback only")
    os.environ.update(
        ADBOT_API_KEYS=key, ADBOT_DATABASE_URL=f"sqlite:///{directory}/probe.db",
        ADBOT_REDIS_URL="", ADBOT_ENVIRONMENT="development", ADBOT_AI_PROVIDER="local" if provider else "disabled",
        ADBOT_AI_PROVIDER_ORDER=" ", ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_BASE_URL=(provider or "http://127.0.0.1:9") + "/v1", ADBOT_AI_MODEL="local-diagnostic",
        ADBOT_AI_OLLAMA_NATIVE="false", ADBOT_AI_API_KEY=secrets.token_hex(32),
        ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_MODE="true", ADBOT_RATE_PER_MINUTE="10000",
        ADBOT_ALLOWED_HOSTS="localhost,127.0.0.1,testserver", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path(directory) / "artifacts"),
    )
    os.environ.update(env or {})
    from app.main import app
    from app.db import Base, engine
    from fastapi.testclient import TestClient
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN")
        Base.metadata.create_all(connection)
    try:
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + key})
            yield client
    finally:
        engine.dispose()


def admit(client, address, objective, *, start="/", options=None, config=None):
    assert urlsplit(address + start).hostname == "127.0.0.1"
    create = client.post("/api/websites", json=dict(
        name="Local " + secrets.token_hex(6), base_url=address + start,
        allowed_domains=["127.0.0.1"], authorized=True, configuration=dict(
            respect_robots=False, delay_seconds=0.1, max_duration_seconds=180, max_pages=30,
            screenshots=False, retries=1, navigation_timeout_ms=5000,
        ) | (config or {})))
    if create.status_code != 201:
        raise RuntimeError(create.json().get("detail", "Fixture registration failed"))
    data = dict(website_id=create.json()["id"], objective=objective, mode="autonomous",
                max_steps=40, max_tokens=60000, memory_enabled=False, visual_reasoning=False,
                session_persistence=False, allow_form_input=False, allow_search_input=False,
                allow_downloads=False) | (options or {})
    preview = client.post("/api/agent/preview", json=data)
    response = client.post("/api/agent/tasks", json=data)
    return response, preview


async def execute_queued(identifier, *, interrupt_after=None, allowed=None):
    """Close the real browser once, after a durable checkpoint. No writes to the job under test."""
    from app.agent.runner import AgentRunner
    from app.browser import BrowserCrashed
    from app.db import AgentTask, AgentStep, transaction
    from app.jobs import claim
    from app.worker import execute
    from sqlalchemy import select
    saved = AgentRunner.checkpoint
    attempts, interruption = [], []

    async def interrupted(runner, controller):
        await saved(runner, controller)
        if not interrupt_after or interruption:
            return
        with transaction() as session:
            task = session.get(AgentTask, identifier)
            stored = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier)).all()
            paths = {urlsplit(step.observation["url"]).path +
                     (("?" + urlsplit(step.observation["url"]).query) if urlsplit(step.observation["url"]).query else "")
                     for step in stored if step.observation.get("http_status") == 200}
            observed = len(paths if allowed is None else paths & set(allowed))
            if observed < interrupt_after:
                return
            interruption.append(dict(pages=observed, records=len(task.memory.get("directory", {}).get("records", {}))))
        await controller.page.context.browser.close()
        raise BrowserCrashed("Injected disconnect after persisted observation")

    with patch.object(AgentRunner, "checkpoint", interrupted):
        for _ in range(2):
            lease = claim()
            if lease is None:
                break
            if lease[0] != identifier:
                raise RuntimeError("Non-isolated queue")
            await asyncio.wait_for(execute(*lease), timeout=420)
            with transaction() as session:
                from app.db import Job
                status = session.get(Job, identifier).status
            attempts.append(status)
            if status != "queued":
                break
    return dict(attempts=attempts, interruption=interruption)
