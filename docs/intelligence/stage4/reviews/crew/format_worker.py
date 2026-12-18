"""Real Chromium and SQLite jobs with an optimistic simulated selection and verifier."""
import asyncio
from html import escape
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser import LocalPage, start  # noqa: E402

FIELDS = {
    "vertical": ("<table><tr><th>Price</th><td>€18</td></tr>"
                 "<tr><th>Category</th><td>Travel</td></tr></table>", "Price €18"),
    "horizontal": ("<table><thead><tr><th>Plan</th><th>Price</th></tr></thead>"
                   "<tbody><tr><td>River Trial</td><td>€18</td></tr></tbody></table>", "River Trial €18"),
    "field": ("<p>Price: €18</p>", "Price: €18"),
}
ALTERNATIVES = {"same": "River Trial costs €18.00.", "disputed": "River Trial costs €63.",
                "unrelated": "River Trial Max costs €63."}


def provider(quote, calls):
    async def cast(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "decide":
            return schema(decision="FAIL", observation="The entire page was read.",
                          text="Insufficient support.", reason="No further information.",
                          expected_result="Retain verified records", confidence=1)
        if kind == "synthesize" and "excerpts" in payload:
            return schema(numbers=[e["number"] for e in payload["excerpts"] if e["quote"] == quote])
        ids = [e["id"] for e in payload["evidence"] if e["quote"] == quote]
        if kind == "synthesize":
            return schema(claims=[{"text": quote, "evidence_ids": ids}] if ids else [])
        if kind == "verify":
            return schema(complete=bool(ids), explanation="Favorable simulated verification",
                          checks=[{"criterion": c, "met": bool(ids), "evidence_ids": ids}
                                  for c in payload["success_criteria"]])
        raise RuntimeError("Unexpected model request type")
    return cast


async def exercise(server, client, layout, variant, offer, *, prose_audit=False):
    from app.agent.model import ModelClient
    from app.agent.claim_review import publishable
    from app.db import AgentTask, transaction
    from app.jobs import claim
    from app.worker import execute

    html, field = FIELDS[layout]
    prose = ALTERNATIVES[variant] + " This is the current catalog."
    server.html = ("<!doctype html><title>River Trial</title><main><h1>River Trial</h1>"
                   + html + "<p>" + escape(prose) + "</p></main>").encode()
    server.hits = 0
    chosen = field if offer == "display" else prose
    authorized = {"name": "Catalog", "base_url": f"http://127.0.0.1:{server.server_port}/",
                  "allowed_domains": ["127.0.0.1"], "authorized": True,
                  "configuration": {"max_pages": 2, "max_depth": 1, "max_duration_seconds": 60,
                                    "delay_seconds": 0.1, "screenshots": False,
                                    "retries": 0, "discover_links": False}}
    web = client.post("/api/websites", json=authorized).raise_for_status().json()
    task = {"website_id": web["id"], "objective": "What is the price of River Trial?", "mode": "autonomous",
            "max_steps": 4, "max_tokens": 20000, "memory_enabled": False, "allow_search_input": False,
            "allow_form_input": False, "allow_downloads": False}
    pending = client.post("/api/agent/tasks", json=task).raise_for_status().json()
    job = claim()
    if not job or job[0] != pending["id"]:
        raise RuntimeError("Unexpected task")
    calls = []
    start_time = time.perf_counter()
    with patch.object(ModelClient, "request", provider(chosen, calls)):
        await execute(*job)
    elapsed = time.perf_counter() - start_time
    output = client.get("/api/agent/tasks/" + job[0]).raise_for_status().json()
    status = output["status"]
    with transaction() as session:
        task = session.get(AgentTask, job[0])
        answer = task.result or {}
        receipt = task.memory.get("claim_review", {})
        seen = {e["id"]: e["quote"] for e in task.memory.get("evidence", [])}
        published = any(c["text"] == chosen and {seen.get(k) for k in c["evidence_ids"]} == {chosen}
                        for c in answer.get("claims", []))
        current = publishable(answer, task.memory, require_receipt=True)
    if prose_audit:
        result = output["result"] or {}
        verification = result.get("verification", {})
        execution = output["execution"]
        return {"layout": layout, "variant": variant, "status": status, "elapsed_ms": round(elapsed * 1000, 3),
                "both_seen": {field, prose} <= set(seen.values()), "page_loads": server.hits,
                "partial": result.get("partial", False), "candidate_retained": published,
                "public_candidate": any(c["text"] == chosen for c in result.get("claims", [])),
                "public_support_count": len(verification.get("supported_criteria", {})),
                "public_missing_count": len(verification.get("missing_criteria", [])),
                "public_verified_evidence": execution.get("verified_evidence_count"),
                "coverage_verified": execution["coverage_verified"], "live_outcome": execution["assessment"]["outcome"],
                "complete": verification.get("complete"), "publishable": current}
    return {"layout": layout, "variant": variant, "proposal": offer, "status": status,
            "elapsed_ms": round(elapsed * 1000, 3), "published": published, "publishable": current,
            "both_seen": {field, prose} <= set(seen.values()), "roles": receipt.get("roles", []),
            "disputed": bool(receipt.get("disputed")), "simulated_calls": calls, "page_loads": server.hits}


def launch(*, prose_audit=False):
    from app.main import app
    from app.config import settings
    from fastapi.testclient import TestClient

    cfg = settings()
    cfg.fixture_mode = True
    cfg.ai_provider = "local"
    cfg.ai_model = "synthetic"
    cfg.ai_retries = 0
    cfg.agent_parallel_review = False
    rows = []
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalPage) as server:
        cfg.fixture_port = server.server_port
        cfg.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TestClient(app) as client:
                client.headers.update({"Authorization": "Bearer " + cfg.api_keys.split(",")[0]})
                next_start = time.monotonic()
                for layout in FIELDS:
                    for variant in ALTERNATIVES:
                        for offer in (("prose",) if prose_audit else ("display", "prose")):
                            if (remaining := next_start - time.monotonic()) > 0:
                                time.sleep(remaining)
                            next_start = time.monotonic() + max(2.4, 300 / cfg.rate_per_minute)
                            row = asyncio.run(exercise(server, client, layout, variant, offer, prose_audit=prose_audit))
                            rows.append(row)
                            print(layout, variant, offer, row["status"], row["both_seen"], row.get("published"),
                                  row["publishable"], file=sys.stderr, flush=True)
        finally:
            server.shutdown()
            thread.join(5)
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-crew-fields-") as root:
        engine = start(root)
        try:
            launch()
        finally:
            engine.dispose()
