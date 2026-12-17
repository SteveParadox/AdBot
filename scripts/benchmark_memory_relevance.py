#!/usr/bin/env python3
"""Run this same development probe against either clean local worktree."""
import argparse
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time


def run(tree, scratch):
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "backend/app"], cwd=tree, check=True)
    os.chdir(scratch)
    sys.path.insert(0, str(tree / "backend"))
    for key in list(os.environ):
        if key.startswith("ADBOT_"):
            del os.environ[key]
    os.environ.update(ADBOT_DATABASE_URL="sqlite:///" + str(scratch / "probe.db"),
                      ADBOT_API_KEYS="synthetic-probe-000000000000000000000000", ADBOT_MEMORY_ENABLED="true",
                      ADBOT_MEMORY_CONTEXT_TOKENS="4000", ADBOT_MEMORY_VECTOR_ENABLED="false")
    from app.cognition.memory import service
    from app.cognition.memory.integration import filter_current
    from app.cognition.memory.schemas import Candidate, Search
    from app.db import Base, engine, transaction

    Base.metadata.create_all(engine)
    scope = service.Scope("fixture")
    cases = {"invoices": "invoice", "Bristle batteries": "battery", "lanterns": "lantern", "permits": "permit",
             "carriers": "carrier", "census": "census", "inventories": "inventory", "catalogues": "catalogue"}
    samples = []

    with transaction() as session:
        def add(content, **kwargs):
            return service.ingest(session, scope.owner, Candidate(
                category="semantic", kind="user", content=content,
                provenance=[{"type": "user", "reference": "human"}], **kwargs))

        references = {query: add(f"The stored {name} belongs to Bristle Inc.", importance=.45)
                      for query, name in cases.items()}
        add("Bristle Inc. occupies two floors.", importance=1, confidence=1)
        entity = "Trident Northern dividend"
        target = add("Trident Northern authorizes a quarterly dividend.",
                     subject="Trident Northern", predicate="dividend", object="quarterly", importance=.35, confidence=.15)
        references[entity] = target
        add("Trident Southern dividend schedule.", subject="Trident", predicate="dividend",
            object="monthly", importance=1, confidence=1)
        for query, expected in references.items():
            result = service.retrieve(session, scope, Search(query=query, limit=2))
            top = next(iter(result["items"]), {})
            samples.append({"query": query, "expected": expected.content, "actual": top.get("content"),
                            "correct": top.get("id") == expected.id, "retrieval_ms": result["metrics"]["retrieval_ms"]})
        negative = service.retrieve(session, scope, Search(query="absent", limit=2))
        cached = service.context(session, scope, entity, budget=4000)["items"]
        assert any(row["id"] == target.id for row in cached), "Stale case needs a cached match"
        # The interval ends between packing and the next synthesis request.
        target.valid_until = time.time() - 1

    refreshed = filter_current(scope.owner, cached)
    return {
        "suite": "memory-relevance-dev-v1", "commit": sha, "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version, "model_calls": 0, "embeddings": False, "context_bytes": 4000,
        "search_limit": 2, "cases": samples, "first_rank_hits": sum(item["correct"] for item in samples),
        "absent_results": len(negative["items"]),
        "stale_hint_returned": any(row["id"] == target.id for row in refreshed),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="adbot-memory-probe-") as directory:
        print(json.dumps(run(args.tree.resolve(), Path(directory)), indent=2))
