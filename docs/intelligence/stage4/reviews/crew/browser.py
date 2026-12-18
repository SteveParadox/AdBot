"""Browser integration audit. Grade separately after each arm finishes."""
import asyncio
import csv
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import random
import resource
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = Path.cwd()
sys.path[:0] = [str(BASE / "backend"), str(BASE / "scripts")]
from benchmark_stage4_coordination import start, state  # noqa: E402

# Chosen to compare independent families, including false positives and valid controls.
OBJECTIVES = [
    ("Compare Norwich and Gannet on price.",
     "addition wrong_sum alternative present explicit_negative monthly_inferred contrary_order "
     "role_mix cross_price proxy wrong_package scope_transfer monthly"),
    ("Compare Ibis and Falcon on price.", "percentage percentage_role quotation_conflict"),
    ("Compare Lake and Moss on price.", "price_role"),
    ("Compare Mesa and Otter on price.", "nominal_cost inconsistent_cost"),
    ("Compare Mesa and Otter on height.", "same_metric wrong_metric"),
    ("Compare Lake and Moss on weight.", "weight_alias weight_actor equivalent"),
]


class LocalPage(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body, mime = self.server.html, "text/html"
            self.server.hits += 1
        elif self.path == "/robots.txt":
            body, mime = b"User-agent: *\nAllow: /\n", "text/plain"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        return


def favorable(answer, citations, calls):
    async def cast(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "decide":
            return schema(decision="FAIL", observation="Read the available observations.",
                          text="Insufficient support.", reason="No further evidence available.",
                          expected_result="Preserve partial observations", confidence=1)
        refs = [e["id"] for e in payload["evidence"] if e["quote"] in citations]
        if kind == "synthesize":
            claim = {"text": answer, "evidence_ids": refs}
            return schema(claims=[claim] if len(refs) == 2 else [])
        if kind == "verify":
            return schema(complete=True, explanation="Favorable simulated verifier",
                          checks=[{"criterion": c, "met": True, "evidence_ids": refs}
                                  for c in payload["success_criteria"]])
        raise RuntimeError("Unexpected model request type")

    return cast


async def exercise(server, client, identifier, aim, item, paired):
    from app.agent.model import ModelClient
    from app.agent.claim_review import publishable
    from app.config import settings
    from app.db import AgentTask, transaction
    from app.jobs import claim
    from app.worker import execute

    settings().agent_parallel_review = paired
    snippets = [item[i] + " This is a published figure." for i in ("left", "right", "extra")]
    body = "".join(f"<p>{escape(s)}</p>" for s in snippets)
    server.html = ("<!doctype html><title>Bulletin</title><main><h1>Bulletin</h1>" + body + "</main>").encode()
    server.hits = 0
    address = f"http://127.0.0.1:{server.server_port}/"
    authorized = {"name": "Bulletin", "base_url": address, "allowed_domains": ["127.0.0.1"],
                  "authorized": True, "configuration": {"max_pages": 2, "max_depth": 1,
                  "max_duration_seconds": 60, "delay_seconds": 0.1, "screenshots": False,
                  "retries": 0, "discover_links": False}}
    website = client.post("/api/websites", json=authorized).raise_for_status().json()
    options = {"website_id": website["id"], "objective": aim, "mode": "autonomous",
               "max_steps": 4, "max_tokens": 20000, "memory_enabled": False, "allow_search_input": False,
               "allow_form_input": False, "allow_downloads": False}
    created = client.post("/api/agent/tasks", json=options).raise_for_status().json()
    job = claim()
    if not job or job[0] != created["id"]:
        raise AssertionError("Wrong task")
    calls = []
    start_time = time.perf_counter()
    with patch.object(ModelClient, "request", favorable(item["assertion"], set(snippets[:2]), calls)):
        await execute(*job)
    elapsed = time.perf_counter() - start_time
    task = client.get("/api/agent/tasks/" + job[0]).raise_for_status().json()
    actions = client.get("/api/agent/tasks/" + job[0] + "/steps").raise_for_status().json()["items"]
    with transaction() as session:
        saved = session.get(AgentTask, job[0])
        answer = saved.result or {}
        receipt = saved.memory.get("claim_review", {})
        seen = {e["id"]: e["quote"] for e in saved.memory.get("evidence", [])}
        published = any(c["text"] == item["assertion"] and
                        {seen.get(k) for k in c["evidence_ids"]} == set(snippets[:2])
                        for c in answer.get("claims", []))
        current = publishable(answer, saved.memory, require_receipt=True)
    return {"id": identifier, "parallel": paired, "elapsed_ms": round(1000 * elapsed, 3),
            "status": task["status"], "published": published, "publishable": current,
            "verification_complete": (answer.get("verification") or {}).get("complete") is True,
            "all_observed": set(snippets) <= set(seen.values()), "seen_count": len(seen),
            "both_citations_seen": set(snippets[:2]) <= set(seen.values()),
            "roles": receipt.get("roles", []), "disputed": bool(receipt.get("disputed")),
            "mode": receipt.get("mode"), "vetoes": receipt.get("vetoes"),
            "simulated_calls": calls, "page_loads": server.hits,
            "actions": [(s.get("decision") or {}).get("decision", "unknown") for s in actions],
            **state(job[0])}


def launch():
    from app.main import app
    from app.config import settings
    from fastapi.testclient import TestClient

    data = HERE / "cases.tsv"
    with data.open(encoding="utf-8") as f:
        specimens = {row["id"]: {k: row[k] for k in ("assertion", "left", "right", "extra")}
                     for row in csv.DictReader(f, delimiter="\t")}
    tasks = [(k, aim) for aim, names in OBJECTIVES for k in names.split()]
    if len(sys.argv) > 1:
        tasks = tasks[:int(sys.argv[1])]
    rng = random.Random(205)
    rows = []
    cfg = settings()
    cfg.fixture_mode = True
    cfg.ai_provider = "local"
    cfg.ai_model = "synthetic"
    cfg.ai_retries = 0
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalPage) as server:
        cfg.fixture_port = server.server_port
        cfg.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TestClient(app) as client:
                client.headers.update({"Authorization": "Bearer " + cfg.api_keys.split(",")[0]})
                # Four local API calls per job. Pace job starts under the normal rate limit.
                interval = max(2.4, 300 / cfg.rate_per_minute)
                next_start = time.monotonic()
                for k, aim in tasks:
                    for paired in rng.sample([False, True], 2):
                        if (remaining := next_start - time.monotonic()) > 0:
                            time.sleep(remaining)
                        next_start = time.monotonic() + interval
                        row = asyncio.run(exercise(server, client, k, aim, specimens[k], paired))
                        rows.append(row)
                        print(k, paired, row["status"], row["all_observed"], row["published"],
                              row["publishable"], file=sys.stderr, flush=True)
        finally:
            server.shutdown()
            thread.join(5)
    print(json.dumps({"dataset": sha256(data.read_bytes()).hexdigest(),
                      "peak_rss_kib_driver": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "rows": rows}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-crew-") as root:
        engine = start(root)
        try:
            launch()
        finally:
            engine.dispose()
