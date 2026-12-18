"""Independent offline exerciser. Expected outputs are never read here."""

import argparse
import asyncio
import hashlib
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from unittest.mock import patch
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
INPUTS = ["web.json", "math.json", "plans.py"]


def read(filename):
    return json.loads((HERE / filename).read_bytes())


def handle_source(handler):
    path = urlsplit(handler.path).path
    server = handler.server
    server.hits.append([handler.command, path])
    if path == "/robots.txt":
        content, kind, status = "User-agent: *\nAllow: /\n", "text/plain", 200
    elif path == "/favicon.ico":
        content, kind, status = "", "image/x-icon", 204
    else:
        status, quote, links, *redirect = server.pages.get(path, [404, "", []])
        if redirect:
            handler.send_response(status)
            handler.send_header("Location", redirect[0])
            handler.end_headers()
            return
        title = "Copper Annex" if path == "/a" and server.named else "Facts"
        content = "<!doctype html><title>" + title + "</title><main>"
        if quote:
            content += "<p>" + escape(quote) + "</p>"
        for url, label in links:
            content += '<p><a href="' + escape(url) + '">' + escape(label) + "</a></p>"
        content += "</main>"
        kind = "text/html"
    handler.send_response(status)
    handler.send_header("Content-Type", kind + "; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    if handler.command == "GET":
        handler.wfile.write(content.encode())


class Handler(BaseHTTPRequestHandler):
    do_GET = do_HEAD = do_POST = handle_source

    def log_message(self, *args):
        pass


def simulated(calls):
    async def reply(self, kind, payload, schema, account, *args, **kwargs):
        reservation = await account(80, 32, 0, True, {"provider": "local", "model": "simulation"})
        calls.append(kind)
        await account(80, 32, 0, False, reservation)
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "decide":
            return schema(
                decision="OBSERVE",
                observation="Inspect current view",
                reason="Look for more evidence",
                expected_result="A useful observation",
                confidence=0.9,
            )
        candidates = [
            r
            for r in payload.get("excerpts", payload.get("evidence", []))
            if re.search(r"\d", r.get("quote", ""))
        ][:1]
        if kind == "synthesize":
            if "excerpts" in payload:
                return schema(numbers=[r["number"] for r in candidates])
            return schema(claims=[{"text": r["quote"], "evidence_ids": [r["id"]]} for r in candidates])
        if kind == "verify":
            ids = [r["id"] for r in candidates]
            return schema(
                complete=bool(ids),
                explanation="Simulated numeric witness",
                checks=[
                    {"criterion": k, "met": bool(ids), "evidence_ids": ids}
                    for k in payload["success_criteria"]
                ],
            )
        raise AssertionError("Unexpected model purpose " + kind)

    return reply


async def web_job(client, site, server, case, calls):
    from sqlalchemy import select

    from app.db import AgentStep, transaction
    from app.jobs import claim
    from app.worker import execute

    server.pages = case["pages"]
    server.named = any(label == "Copper Annex" for _, label in server.pages["/"][2])
    server.hits = []
    calls.clear()
    start = time.monotonic()
    pending = (
        client.post(
            "/api/agent/tasks",
            json={
                "website_id": site["id"],
                "objective": case["objective"],
                "mode": "autonomous",
                "max_steps": case["steps"],
                "max_tokens": 20000,
                "memory_enabled": False,
                "visual_reasoning": False,
                "allow_search_input": False,
                "allow_form_input": False,
                "allow_downloads": False,
            },
        )
        .raise_for_status()
        .json()
    )
    job = claim()
    assert job and job[0] == pending["id"]
    await execute(*job)
    item = client.get("/api/agent/tasks/" + job[0]).raise_for_status().json()
    elapsed = time.monotonic() - start
    records = {}
    for record in item["result"].get("evidence", []):
        records[record["id"]] = [urlsplit(record["url"]).path, record.get("quote")]
    claims = [
        [c["text"], [records.get(i) for i in c["evidence_ids"]]] for c in item["result"].get("claims", [])
    ]
    planning = item["planning"] or {}
    issues = [[r["step"], r["cause"], r["required"]] for r in planning.get("read_issues", [])]
    with transaction() as session:
        steps = [
            [
                s.number,
                urlsplit(s.observation.get("url", "")).path,
                s.observation.get("http_status"),
                s.decision.get("decision"),
                urlsplit(s.decision.get("url") or "").path,
                s.status,
                s.outcome.get("read_recovery"),
            ]
            for s in session.scalars(
                select(AgentStep).where(AgentStep.job_id == job[0]).order_by(AgentStep.number)
            )
        ]
    return {
        "status": item["status"],
        "outcome": item["execution"]["assessment"]["outcome"],
        "complete": item["result"].get("verification", {}).get("complete") is True,
        "claims": claims,
        "issues": issues,
        "steps": steps,
        "requests": list(server.hits),
        "calls": list(calls),
        "admitted": item["model_calls"],
        "seconds": round(elapsed, 4),
    }


def browser():
    from fastapi.testclient import TestClient

    from app.agent.model import ModelClient
    from app.config import settings
    from app.db import Base, engine
    from app.main import app

    Base.metadata.create_all(engine)
    cfg = settings()
    results = {}
    calls = []
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.hits, server.pages, server.named = [], {}, False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (
                patch.object(cfg, "fixture_mode", True),
                patch.object(cfg, "fixture_port", server.server_port),
                patch.object(cfg, "ai_provider", "local"),
                patch.object(ModelClient, "request", simulated(calls)),
                TestClient(app) as client,
            ):
                client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
                site = (
                    client.post(
                        "/api/websites",
                        json={
                            "name": "Independent reviewer loopback",
                            "base_url": f"http://127.0.0.1:{server.server_port}/",
                            "allowed_domains": ["127.0.0.1"],
                            "authorized": True,
                            "configuration": {
                                "max_pages": 8,
                                "max_depth": 3,
                                "delay_seconds": 0.1,
                                "screenshots": False,
                                "retries": 0,
                                "discover_links": False,
                                "max_duration_seconds": 90,
                                "excluded_patterns": ["*/forbidden"],
                            },
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                for case in read("web.json"):
                    value = asyncio.run(web_job(client, site, server, case, calls))
                    results[case["id"]] = value
                    print(case["id"], value["outcome"], len(value["steps"]), flush=True)
        finally:
            server.shutdown()
            thread.join()
    return results


async def reason():
    from app.cognition.solver import solve
    from app.research.contracts import Mode, Question, budget_for, route
    from app.research.service import Research

    async def noop(*args, **kwargs):
        pass

    rows = {}
    for ident, text in read("math.json").items():
        q = Question(question=text)
        intent, mode = route(q, [])
        rows[ident] = {"route": str(mode), "intent": intent}
        if mode != Mode.DIRECT or solve(text) is None:
            continue
        gate = asyncio.Event()
        gate.set()
        task = Research("synthetic", q, mode, intent, budget_for(mode), time.monotonic() + 45, [], noop, gate)
        result = await task.run()
        rows[ident].update(
            calculation=result["calculation"],
            verdict=result["verification"],
            calls=task.metrics.get("model_calls"),
        )
    return rows


def exercise(revision, out, groups):
    scratch = Path.cwd()
    for key in tuple(os.environ):
        if key.startswith("ADBOT_"):
            del os.environ[key]
    os.environ.update(
        ADBOT_DATABASE_URL=f"sqlite:///{scratch}/review.db",
        ADBOT_ENVIRONMENT="development",
        ADBOT_API_KEYS=secrets.token_hex(32),
        ADBOT_REDIS_URL="",
        ADBOT_MEMORY_ENABLED="false",
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_MODEL="simulation",
        ADBOT_AI_RETRIES="0",
        ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_RESEARCH_ENABLED="false",
        ADBOT_ARTIFACT_DIR=str(scratch / "files"),
        ADBOT_AUTHORIZED_DOMAINS="example.invalid",
        ADBOT_MAX_CONCURRENCY="4",
        ADBOT_MAX_CONCURRENT_AGENTS="4",
        ADBOT_MAX_IO_THREADS="4",
        ADBOT_RATE_PER_MINUTE="10000",
        ADBOT_PUBLIC_RATE_PER_MINUTE="10000",
    )
    sys.path.insert(0, str(scratch / "backend"))
    sys.path.insert(1, str(HERE))
    import plans

    data = {
        "revision": revision,
        "inputs": {p: hashlib.sha256((HERE / p).read_bytes()).hexdigest() for p in INPUTS},
    }
    for name, function in (
        ("plans", plans.exercise),
        ("math", lambda: asyncio.run(reason())),
        ("web", browser),
    ):
        if name in groups:
            start = time.monotonic()
            data[name] = function()
            data[name + "_seconds"] = round(time.monotonic() - start, 4)
            print(name, "done", flush=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("outfile", type=Path)
    parser.add_argument("groups", nargs="+", choices=["plans", "math", "web"])
    parser.add_argument("--archived", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.revision):
        raise ValueError("Use an exact commit SHA")
    if args.archived:
        exercise(args.revision, args.outfile, args.groups)
        return
    with tempfile.TemporaryDirectory() as directory:
        data = subprocess.check_output(["git", "archive", args.revision, "backend/app"])
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(directory, filter="data")
        subprocess.run(
            [
                sys.executable,
                "-IB",
                str(HERE / "collect.py"),
                args.revision,
                str(args.outfile.resolve()),
                *args.groups,
                "--archived",
            ],
            cwd=directory,
            check=True,
        )


if __name__ == "__main__":
    main()
