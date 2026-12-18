"""Read fixed development inputs, never the answer key. See PROTOCOL.md."""
import argparse
import asyncio
from contextlib import chdir, contextmanager
import hashlib
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
SEED = 370214


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(worker):
    receipt = worker.memory.get("claim_review", {})
    return {k: receipt.get(k) for k in ("mode", "roles", "vetoes", "observations", "disputed")}


@contextmanager
def timing(row):
    cpu = time.process_time()
    start = time.perf_counter()
    yield
    row["elapsed_ms"] = round(1000 * (time.perf_counter() - start), 4)
    row["cpu_ms"] = round(1000 * (time.process_time() - cpu), 4)


def paired(cases, repetitions):
    rng = random.Random(SEED)
    for trial in range(repetitions):
        for case in rng.sample(cases, len(cases)):
            for parallel in rng.sample([False, True], 2):
                yield case, {"key": case["key"], "trial": trial, "parallel": parallel}


def graph(cases):
    """Exercise cross-batch reconciliation of already checked factual references."""
    from app.research.graph import reconcile

    rows = []
    for case in cases:
        evidence = {str(n): {"source_id": str(n), "kind": "quote", "quote": text}
                    for n, text in enumerate(case["observations"])}
        sources = {i: {"url": f"https://source{i}.invalid/", "independence_group": i} for i in evidence}
        claim = {"kind": "fact", "text": case["claim"], "evidence": ["0", "1"]}
        resolved, result, disputed, _ = reconcile([claim], evidence, sources)
        rows.append({"key": case["key"], "disputed": disputed, "conflicts": result["conflicts"],
                     "fact_retained": any(item["kind"] == "fact" for item in resolved)})
    return rows


async def measure(cases):
    from app.config import settings
    from app.agent.contracts import Claim
    from app.concurrency import IOExecutor, active_io
    from benchmark_stage4_coordination import check, prepare, state

    rows = []
    async with IOExecutor(4) as pool:
        context = active_io.set(pool)
        try:
            for case, row in paired(cases, 3):
                worker, _, evidence = prepare(("comparative", None, (), case["observations"]))
                claims = [Claim(text=case["claim"], evidence_ids=["1", "2"])]
                settings().agent_parallel_review = row["parallel"]
                with timing(row):
                    findings = await check((worker, claims, evidence))
                row.update(accepted=not findings, findings=findings, **snapshot(worker), **state(worker.id))
                rows.append(row)
        finally:
            active_io.reset(context)
    return {"reviews": rows, "graph": graph(cases)}


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            data = self.server.document
            self.server.visits += 1
        elif self.path == "/robots.txt":
            data = b"User-agent: *\nAllow: /\n"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8" if self.path == "/" else "text/plain")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def proposed(claim, observations, calls):
    """An optimistic provider cites only the two offered input measurements."""
    async def ask(self, kind, payload, schema, *args, **kwargs):
        calls.append({"kind": kind, "payload_bytes": len(json.dumps(payload).encode())})
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "decide":
            return schema(decision="FAIL", reason="No new observations", observation="Single record set",
                          expected_result="Retain the current review", confidence=1, text="Insufficient evidence.")
        evidence = payload["evidence"]
        ids = [r["id"] for r in evidence if r["quote"] in observations[:2]]
        if kind == "synthesize":
            return schema(claims=[{"text": claim, "evidence_ids": ids}] if len(ids) == 2 else [])
        if kind != "verify":
            raise AssertionError("Unexpected model purpose")
        return schema(complete=True, explanation="The cited observations support the proposed conclusion.",
                      checks=[{"criterion": c, "met": True, "evidence_ids": ids}
                              for c in payload["success_criteria"]])
    return ask


async def episode(case, row, server, client):
    from app.agent.model import ModelClient
    from app.config import settings
    from app.db import AgentTask, transaction
    from app.jobs import claim
    from app.worker import execute
    from benchmark_stage4_coordination import state

    settings().agent_parallel_review = row["parallel"]
    observations = [s + " See the current listing for details." for s in case["observations"]]
    first, second = [text.split()[0] for text in observations[:2]]
    page = "<main><h1>Published figures</h1>" + "".join(f"<p>{escape(q)}</p>" for q in observations) + "</main>"
    server.document = ("<!doctype html><title>Published figures</title>" + page).encode()
    server.visits = 0
    response = client.post("/api/websites", json={
        "name": "Local figures", "base_url": f"http://127.0.0.1:{server.server_port}/",
        "allowed_domains": ["127.0.0.1"], "authorized": True, "configuration": {
            "max_pages": 2, "max_depth": 1, "delay_seconds": 0.1, "max_duration_seconds": 90,
            "screenshots": False, "discover_links": False, "retries": 0,
        },
    })
    site = response.raise_for_status().json()
    objective = f"Compare {first} and {second} on price."
    task = client.post("/api/agent/tasks", json={
        "website_id": site["id"], "objective": objective, "mode": "autonomous",
        "max_steps": 4, "max_tokens": 20000, "memory_enabled": False,
        "allow_search_input": False, "allow_form_input": False, "allow_downloads": False,
    }).raise_for_status().json()
    job = claim()
    if not job or job[0] != task["id"]:
        raise RuntimeError("Wrong task")
    calls = []
    with patch.object(ModelClient, "request", proposed(case["claim"], observations, calls)), timing(row):
        await execute(*job)
    saved = client.get("/api/agent/tasks/" + job[0]).raise_for_status().json()
    steps = client.get("/api/agent/tasks/" + job[0] + "/steps").raise_for_status().json()["items"]
    with transaction() as session:
        task = session.get(AgentTask, job[0])
        result = task.result or {}
        row.update(snapshot(task))
        evidence = {item["id"]: item["quote"] for item in task.memory.get("evidence", ())}
        row["all_observed"] = set(observations) <= set(evidence.values())
        row["published"] = result.get("verification", {}).get("complete") is True
        row["literal"] = any(c["text"] == case["claim"] and
                             {evidence.get(i) for i in c["evidence_ids"]} == set(observations[:2])
                             for c in result.get("claims", []))
        row["retained_claims"] = len(result.get("claims", []))
    row.update(status=saved["status"], calls=calls, visits=server.visits,
               steps=[(s.get("decision") or {}).get("decision", "unknown") for s in steps], **state(job[0]))
    return row


def browser(cases, limit):
    from app.config import settings
    from app.main import app
    from fastapi.testclient import TestClient

    cfg = settings()
    cfg.fixture_mode = True
    cfg.ai_provider = "local"
    cfg.ai_model = "fixture"
    cfg.ai_retries = 0
    rows = []
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        cfg.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
        cfg.fixture_port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TestClient(app) as client:
                client.headers.update({"Authorization": "Bearer " + cfg.api_keys.split(",")[0]})
                for case, row in paired([c for c in cases if c["browser"]][:limit], 1):
                    rows.append(asyncio.run(episode(case, row, server, client)))
                    print(row["key"], row["parallel"], row["status"], row["vetoes"],
                          row["all_observed"], row["published"], flush=True)
        finally:
            server.shutdown()
            thread.join(5)
    return {"browser": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("out", type=Path)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}"], text=True
    ).strip()
    path = HERE / "cases.jsonl"
    cases = [json.loads(row) for row in path.read_text().splitlines()]
    result = {"version": 1, "revision": revision, "seed": SEED, "io_workers": 4,
              "inputs_sha256": fingerprint(path), "probe_sha256": fingerprint(Path(__file__)),
              "python": platform.python_version(), "model": "simulated" if args.browser else "none",
              "inference_usd": 0, "provider_tokens": 0, "provider_calls": 0}
    archive = subprocess.check_output(["git", "archive", revision, "backend", "scripts/benchmark_stage4_coordination.py"])
    with tempfile.TemporaryDirectory(prefix="adbot-team-") as root:
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(root, filter="data")
        backend = Path(root) / "backend"
        sys.path[:0] = [str(backend), str(Path(root) / "scripts")]
        with chdir(backend):
            from benchmark_stage4_coordination import start
            engine = start(root)
            try:
                result.update(browser(cases, args.limit) if args.browser else asyncio.run(measure(cases)))
            finally:
                engine.dispose()
    result["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with args.out.open("x") as out:
        json.dump(result, out, ensure_ascii=False, separators=(",", ":"))
        out.write("\n")


if __name__ == "__main__":
    main()
