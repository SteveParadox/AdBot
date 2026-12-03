#!/usr/bin/env python3
"""Offline synthetic retrieval benchmark. Never touches configured user data.

Run with the backend virtualenv from repo root. Results are JSON on stdout.
This is not an official LongMemEval/LoCoMo score or a live model benchmark.
"""
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
folder = tempfile.TemporaryDirectory(prefix="adbot-memory-benchmark-")
os.environ.update(ADBOT_DATABASE_URL="sqlite:///" + str(Path(folder.name) / "benchmark.db"),
                  ADBOT_API_KEYS="benchmark-fixture-key-00000000000000000000000", ADBOT_MEMORY_ENABLED="true")

from sqlalchemy import select  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import AgentMemory, Base, MemoryEntry, Website, engine, transaction  # noqa: E402
from app.agent.memory import relevant_memories  # noqa: E402
from app.cognition.memory.schemas import Candidate, Search  # noqa: E402
from app.cognition.memory.service import Scope, context, ingest, retrieve  # noqa: E402

Base.metadata.create_all(engine)
cfg = settings()
owner = "benchmark-owner"
base = time.time() - 2000
alphabet = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima"]
names = ["atlas" + v for v in alphabet] + [f"noiseproject{i}" for i in range(216)] + ["zenith" + v for v in alphabet]
queries = []
with transaction() as session:
    site = Website(owner=owner, name="Benchmark", base_url="https://example.com", allowed_domains=["example.com"], configuration={})
    session.add(site)
    session.flush()
    site_id = site.id
    for index, name in enumerate(names):
        objective = f"Find the database configuration for project {name}"
        fact = f"Project {name} uses PostgreSQL with pool size {index + 1}."
        old = AgentMemory(owner=owner, website_id=site_id, objective=objective, content={"claims": [{"text": fact}], "evidence": []},
                          created_at=base + index, expires_at=time.time() + 86400)
        session.add(old)
        row = ingest(session, owner, Candidate(category="semantic", kind="user", namespace=site_id, content=fact,
            subject=name, predicate="database", object="PostgreSQL", provenance=[{"type": "user", "reference": "synthetic fixture"}]))
        row.created_at = base + index
        if index < 12 or index >= 228:
            queries.append((objective, name))

results = {}
for mode in ["legacy", "unified"]:
    precision, recall, reciprocal, latency, payload = [], [], [], [], []
    for question, name in queries:
        cfg.memory_enabled = mode != "legacy"
        with transaction() as session:
            start = time.perf_counter()
            if mode == "legacy":
                rows = relevant_memories(session, owner, site_id, question)
                texts = [json.dumps(r) for r in rows]
            else:
                rows = retrieve(session, Scope(owner, site_id), Search(query=question, limit=3))["items"]
                texts = [r["content"] for r in rows]
            latency.append((time.perf_counter() - start) * 1000)
            hits = [i for i, value in enumerate(texts, 1) if name in value]
            precision.append(len(hits) / 3)
            recall.append(int(bool(hits)))
            reciprocal.append(1 / hits[0] if hits else 0)
            payload.append(len(json.dumps(rows).encode()))
    results[mode] = {"precision_at_3": statistics.mean(precision), "recall_at_3": statistics.mean(recall),
                     "mrr": statistics.mean(reciprocal), "latency_ms_p50": statistics.median(latency),
                     "latency_ms_max": max(latency), "retrieval_json_bytes_mean": statistics.mean(payload)}
cfg.memory_enabled = True
with transaction() as session:
    packed = context(session, Scope(owner, site_id), queries[0][0])
    records = session.scalars(select(MemoryEntry)).all()
    full_bytes = len(json.dumps([r.content for r in records]).encode())
    entry_bytes = sum(r.size_bytes for r in records)
    legacy_bytes = sum(len(json.dumps({"objective": r.objective, "content": r.content}).encode()) for r in session.scalars(select(AgentMemory)))
output = {"fixture": {"records": 240, "queries": len(queries), "old_relevant_queries": 12, "recent_relevant_queries": 12,
                      "database": "SQLite", "vector": False, "paid_calls": 0},
          "results": results, "context": {"all_fact_history_bytes": full_bytes, "packed_utf8_token_upper_bound": packed["tokens_upper_bound"],
          "configured_memory_token_bound": cfg.memory_context_tokens},
          "storage": {"legacy_logical_payload_bytes": legacy_bytes, "unified_logical_payload_bytes": entry_bytes,
                      "note": "Logical payloads only; excludes indexes, embeddings, version snapshots, database overhead and backups"},
          "limitations": ["Synthetic lexical retrieval fixture; no live task quality or official dataset score.",
                          "Latency includes version-aware authorization and retrieval-statistics writes; not a production capacity test.",
                          "UTF-8 bytes conservatively bound tokens; no tokenizer/model invocation.",
                          "All-history comparison is an illustration, not the original agent baseline (which already used three hints)."]}
print(json.dumps(output, indent=2))
folder.cleanup()
