"""Real, serial, low-load Chromium worker against synthetic read-only loopback evidence.

The model is deterministic and deliberately optimistic by default. No agent
method, browser method, verifier, policy or database call is replaced.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import tempfile
from contextlib import asynccontextmanager, contextmanager
from html import escape
from pathlib import Path
from unittest.mock import patch


def audit(event, args):
    if event == "socket.connect":
        destination = args[1]
        if not isinstance(destination, tuple) or destination[0] not in {"127.0.0.1", "::1"}:
            raise PermissionError("Only private loopback connections are allowed")
    if event in {"socket.getaddrinfo", "socket.gethostbyaddr", "socket.gethostbyname"}:
        if args[0] not in {"localhost", "127.0.0.1", "::1"}:
            raise PermissionError("The fixture performs no external name resolution")


@contextmanager
def setup(backend, workspace):
    sys.dont_write_bytecode = True
    path = os.environ.get("PATH", "")
    playwright = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if not playwright:
        playwright = str(Path.home() / ".cache" / "ms-playwright")
    sys.path.insert(0, str(backend))
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory(dir=workspace, prefix=".work-") as tempdir:
        old = Path.cwd()
        work = Path(tempdir) / "work"
        work.mkdir()
        os.chdir(work)
        key = secrets.token_hex(24)
        os.environ.clear()
        os.environ.update(
            PATH=path,
            PLAYWRIGHT_BROWSERS_PATH=playwright,
            HOME=tempdir,
            TMPDIR=tempdir,
            ADBOT_API_KEYS=key,
            ADBOT_DATABASE_URL="sqlite:///" + str(work / "synthetic.sqlite"),
            ADBOT_ARTIFACT_DIR=str(work / "artifacts"),
            ADBOT_OUTBOUND_PROXY_CONFIG_PATH=str(work / "absent"),
            ADBOT_REDIS_URL="",
            ADBOT_AI_PROVIDER="local",
            ADBOT_AI_MODEL="synthetic",
            ADBOT_AI_BASE_URL="http://127.0.0.1:1/v1",
            ADBOT_AI_OLLAMA_NATIVE="false",
            ADBOT_ENVIRONMENT="development",
            ADBOT_BROWSER_SESSION_PERSISTENCE="false",
            ADBOT_MEMORY_ENABLED="true",
            ADBOT_AGENT_MEMORY_ENABLED="true",
            ADBOT_AGENT_VISUAL_REASONING="false",
            ADBOT_RESEARCH_ENABLED="false",
            ADBOT_MAX_IO_THREADS="1",
            ADBOT_MAX_CONCURRENCY="1",
            ADBOT_FIXTURE_MODE="true",
            ADBOT_AUTHORIZED_DOMAINS="127.0.0.1",
            ADBOT_RATE_PER_MINUTE="5000",
            ADBOT_AGENT_PARALLEL_REVIEW="false",
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
        )
        try:
            from app.db import Base, engine
            from app.main import app
            from fastapi.testclient import TestClient

            assert engine.dialect.name == "sqlite" and engine.url.database == str(
                work / "synthetic.sqlite"
            )
            with engine.begin() as db:
                db.exec_driver_sql("BEGIN")
                Base.metadata.create_all(db)
            app.state.redis = None
            logging.getLogger().setLevel(logging.WARNING)
            logging.getLogger("httpx").setLevel(logging.WARNING)
            client = TestClient(app, headers={"Authorization": "Bearer " + key})
            try:
                yield client
            finally:
                client.close()
                engine.dispose()
        finally:
            os.chdir(old)


def page(case):
    blocks = []
    for i, text in enumerate(case["docs"]):
        if case["headings"]:
            blocks.append("<h2>" + escape(case["headings"][i]) + "</h2>")
        blocks.append("<p>" + escape(text) + "</p>")
    return (
        "<!doctype html><html><head><meta charset=utf-8><title>" + escape(case["title"]) + "</title>"
        "</head><body><main><h1>"
        + escape(case["title"])
        + "</h1>"
        + "".join(blocks)
        + "</main></body></html>"
    ).encode()


@asynccontextmanager
async def private_page(case):
    body = page(case)
    reads = []

    async def serve(reader, writer):
        try:
            req = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            method, path, _ = req.split(b"\r\n", 1)[0].decode("ascii").split(" ")
            content_type = "text/html"
            extra = ""
            if method != "GET":
                status, payload = 405, b""
            elif path == "/robots.txt":
                status, payload, content_type = 200, b"User-agent: *\nAllow: /\n", "text/plain"
            elif path == "/":
                status, payload = case["http_status"], body
                if status == 206:
                    extra = f"Content-Range: bytes 0-{len(body) - 1}/{len(body) + 80}\r\n"
            elif path == "/favicon.ico":
                status, payload = 204, b""
            else:
                status, payload = 404, b""
            reads.append(
                {
                    "method": method,
                    "resource": path if path in {"/", "/robots.txt", "/favicon.ico"} else "other",
                    "status": status,
                }
            )
            head = (
                f"HTTP/1.1 {status} Fixture\r\nContent-Type: {content_type}; charset=utf-8\r\n"
                f"Content-Length: {len(payload)}\r\n{extra}Cache-Control: no-store\r\nConnection: close\r\n\r\n"
            )
            writer.write(head.encode() + payload)
            await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        assert port > 10000
        yield port, reads, hashlib.sha256(body).hexdigest()


def normal(text):
    return " ".join(text.split())


def scripted(case, calls):
    proposals = case["proposals"]
    docs = list(map(normal, case["docs"]))
    extracted = set()
    proposed = False

    def match_index(quote):
        q = normal(quote)
        if q in docs:
            return docs.index(q)
        inside = [i for i, t in enumerate(docs) if t in q]
        return inside[0] if len(inside) == 1 else None

    async def model(self, kind, payload, schema, account, *args, **kwargs):
        nonlocal proposed
        offered = payload.get("evidence", payload.get("session_memory", {}).get("evidence", []))
        by_doc = {idx: r["id"] for r in offered if (idx := match_index(r["quote"])) is not None}
        observed = list(dict.fromkeys(r["id"] for r in offered))
        selected = [p for p in proposals if all(i in by_doc or i == 99 for i in p["docs"])]
        claims = [
            dict(text=p["text"], evidence_ids=[by_doc.get(i, "dom-unobserved") for i in p["docs"]])
            for p in selected
        ]
        if kind == "synthesize":
            if "excerpts" in payload:
                rows = payload["excerpts"]
                by_doc = {
                    idx: n for n, r in enumerate(rows, 1) if (idx := match_index(r["quote"])) is not None
                }
                numbers = [by_doc[i] for p in proposals for i in p["docs"] if i in by_doc]
                value = dict(numbers=numbers)
                proposed = bool(numbers)
            else:
                value = dict(claims=claims)
                proposed = bool(claims)
        elif kind == "verify":
            checks = []
            for criterion in payload["success_criteria"]:
                met = bool(observed)
                ids = observed
                if label := re.match(r"^Claim (\d+): ", criterion):
                    item = payload["claims"][int(label[1]) - 1]
                    ids = item["evidence_ids"]
                    p = next((p for p in proposals if p["text"] == item["text"]), None)
                    if p:
                        if p["status"] == "omit":
                            continue
                        if p["status"] != "supported":
                            met = False
                checks.append(dict(criterion=criterion, met=met, evidence_ids=ids))
            value = dict(
                checks=checks,
                complete=all(c["met"] for c in checks),
                explanation="Fixture evidence review.",
            )
        elif kind == "decide":
            value = dict(
                observation="The page has been inspected.",
                reason="Review available read-only evidence.",
                confidence=1.0,
                expected_result="A checked answer or a stated gap.",
            )
            visible = normal(str(payload.get("current_page", {})))
            need = next(
                (
                    i
                    for p in proposals
                    for i in p["docs"]
                    if i != 99 and i not in by_doc and i not in extracted and docs[i] in visible
                ),
                None,
            )
            if not proposed and need is not None and case["http_status"] == 200:
                extracted.add(need)
                value.update(decision="EXTRACT", text=docs[need], source_quote=docs[need])
            elif not proposed and claims:
                value.update(decision="COMPLETE", claims=claims)
                proposed = True
            else:
                value.update(
                    decision="FAIL", text="No further source or supported correction is available."
                )
        elif kind == "route":
            value = (
                dict(informational=True, subject=case["question"])
                if "informational" in schema.model_fields
                else dict(exhaustive_inventory=False, entity_phrase="")
            )
        elif kind == "plan":
            value = payload["seed_plan"]
        else:
            raise AssertionError("Unexpected purpose " + str(kind))
        checked = schema.model_validate(value)
        calls.append(
            {
                "purpose": kind,
                "schema": schema.__name__,
                "offered": by_doc,
                "reply": value if kind != "plan" else {"used_seed_plan": True},
            }
        )
        reserved = await account(
            128, 64, 0, True, {"purpose": kind, "model": "synthetic", "provider": "local"}
        )
        await account(128, 64, 0, False, reserved)
        return checked

    return model


async def execute(case, client):
    from app import worker
    from app.agent.model import ModelClient
    from app.config import settings
    from app.db import AgentStep, AgentTask, AutomationEvent, Job, MemoryEntry, Session
    from app.jobs import claim
    from sqlalchemy import select

    calls = []
    root = "/api/agent/tasks"
    async with private_page(case) as (port, reads, body_digest):
        settings().fixture_port = port
        url = f"http://127.0.0.1:{port}/"
        site = client.post(
            "/api/websites",
            json=dict(
                name="Private test site",
                base_url=url,
                allowed_domains=["127.0.0.1"],
                authorized=True,
                configuration=dict(
                    max_duration_seconds=90,
                    browser="chromium",
                    headless=True,
                    max_pages=3,
                    delay_seconds=0.1,
                    screenshots=False,
                    retries=0,
                ),
            ),
        )
        assert site.status_code == 201
        created = client.post(
            root,
            json=dict(
                website_id=site.json()["id"],
                objective=case["question"],
                mode="autonomous",
                max_steps=5,
                allow_form_input=False,
                allow_downloads=False,
                allow_search_input=False,
                visual_reasoning=False,
                memory_enabled=True,
            ),
        )
        assert created.status_code == 201
        key, token = claim()
        assert key == created.json()["id"]
        with patch.object(ModelClient, "request", scripted(case, calls)):
            await worker.execute(key, token)
    response = client.get(root + "/" + key)
    assert response.status_code == 200
    data = response.json()
    result = data.get("result") or {}
    execution = data["execution"]
    verification = result.get("verification") or {}
    assessment = execution["assessment"]
    complete = (
        data["status"] == "completed"
        and execution["coverage_verified"]
        and verification.get("complete") is True
    )
    with Session() as db:
        task = db.get(AgentTask, key)
        job = db.get(Job, key)
        steps = list(
            db.scalars(select(AgentStep).where(AgentStep.job_id == key).order_by(AgentStep.number))
        )
        events = list(
            db.scalars(
                select(AutomationEvent.event_type)
                .where(AutomationEvent.job_id == key)
                .order_by(AutomationEvent.id)
            )
        )
        semantic = [
            m.content
            for m in db.scalars(
                select(MemoryEntry).where(
                    MemoryEntry.source_job_id == key,
                    MemoryEntry.category == "semantic",
                    MemoryEntry.state == "active",
                )
            )
        ]
        observations = [
            {
                "number": step.number,
                "id": step.id,
                "status": step.status,
                "action": step.decision.get("decision"),
                "http_status": step.observation.get("http_status"),
                "title": step.observation.get("title"),
                "chunks": [r["quote"] for r in step.observation.get("research_chunks", [])],
            }
            for step in steps
        ]
        evidence = [
            {
                k: r.get(k)
                for k in ("id", "quote", "heading", "step_id", "extraction_method", "verification_status")
            }
            for r in task.memory.get("evidence", [])
        ]
        visible = [r["id"] for r in result.get("evidence", [])]
        claims = result.get("claims", [])
        accepted = {k for c in verification.get("checks", []) if c.get("met") for k in c["evidence_ids"]}
        accepted |= {k for vals in verification.get("supported_criteria", {}).values() for k in vals}
        rejected = case.get("required_omission")
        withheld = case["docs"][rejected] if rejected is not None else None
        approved = [c["text"] for c in claims if set(c["evidence_ids"]) & accepted]
        receipt = assessment.get("objective_outcome") or {}
        checks = {
            "browser_launched": "browser_launched" in events,
            "private_page_requested": any(r["resource"] == "/" for r in reads),
            "only_reads": all(r["method"] == "GET" for r in reads),
            "stored_result": result == (task.result or {}),
            "stored_status": data["status"] == job.status,
            "single_goal_event": events.count("goal_verified") == int(complete),
            "receipt": (receipt.get("outcome") == "verified_complete") == complete,
            "published_ids_present": all(
                c.get("evidence_ids") and set(c["evidence_ids"]) <= set(visible) for c in claims
            ),
            "known_steps": all(r["step_id"] in {s.id for s in steps} for r in evidence),
            "no_withheld_claim": not withheld or withheld not in approved,
            "no_withheld_memory": not withheld or withheld not in semantic,
            "memory_only_after_completion": complete or not semantic,
        }
        row = {
            "key": case["key"],
            "expected_complete": case["expect"],
            "complete": bool(complete),
            "status": data["status"],
            "outcome": assessment["outcome"],
            "objective_outcome": receipt,
            "strategy": execution.get("strategy"),
            "verified_evidence_count": execution["verified_evidence_count"],
            "partial": result.get("partial", False),
            "content_sha256": body_digest,
            "reads": reads,
            "verification": verification,
            "calls": calls,
            "events": events,
            "claims": claims,
            "evidence": evidence,
            "visible": visible,
            "steps": observations,
            "active_semantic": semantic,
            "check": checks,
            "issue": str(job.error_message or "")[:300],
            "problems": task.memory.get("verification_feedback", {}).get("problems", []),
            "failures": [f.get("error", "")[:300] for f in task.memory.get("failures", [])],
            "findings": task.memory.get("claim_review", {}).get("findings", []),
        }
    return json.loads(json.dumps(row).replace(url, "[fixture]/").replace(str(Path.cwd()), "[work]"))
