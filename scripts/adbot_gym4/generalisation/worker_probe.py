"""Public Chromium API-to-worker diagnostic using ephemeral, local-only fixtures."""

import argparse
import asyncio
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import resource
import secrets
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser_matrix as matrix  # noqa: E402

# This subset requires no external hosts, direct collection limits or driver
# intervention to advance time. No JSON results or plan history are inputs.
SKIP = {"off_scope_record", "off_scope_pager", "row_budget", "ready"}


def grade(case, task, job, answer, steps, host, loads):
    from app.agent.claim_review import publishable

    rows = task.memory.get("directory", {}).get("records", {})
    result = answer.get("result") or {}
    coverage = result.get("directory", {})
    complete = result.get("verification", {}).get("complete")
    outcome = (job.execution_state or {}).get("objective_outcome", {}).get("outcome")
    expected = {matrix.NAMES[i]: matrix.LABELS[c] for i, c in enumerate(case.expected)}
    actual = {r["name"]: r["classification"] for r in rows.values()}
    requested = sorted(name for name, value in expected.items() if value == "match")
    claims = result.get("claims", [])
    published = sorted(c["text"] for c in claims)
    evidence = result.get("evidence", [])
    indexed = {e["id"]: e for e in evidence}
    observations = {s.id: s.observation for s in steps}
    integrity = len(indexed) == len(evidence) == len(claims) and {
        i for c in claims for i in c.get("evidence_ids", [])
    } == set(indexed)
    for claim in claims:
        refs = claim.get("evidence_ids", [])
        ref = indexed.get(refs[0]) if len(refs) == 1 else None
        if not ref or claim["text"] not in matrix.NAMES:
            integrity = False
            continue
        obs = observations.get(ref.get("step_id"), {})
        source = host + "/item/" + str(matrix.NAMES.index(claim["text"]))
        integrity &= (
            ref["url"] == obs.get("url")
            and obs.get("http_status") == 200
            and ref["source_url"] == source
            and ref.get("classification_quote", "") in ref["quote"]
            and any(
                r["name"] == claim["text"] and r["href"] == source and r["quote"] == ref["quote"]
                for r in (obs.get("directory") or {}).get("rows", [])
            )
        )
    receipt = publishable(task.result or {}, task.memory, require_receipt=True)
    status = answer["status"]
    declared = status == "completed" or outcome == "verified_complete" or complete is True
    verified = (
        status == job.status == "completed"
        and outcome == "verified_complete"
        and receipt
        and complete is True
        and result.get("partial") is False
    )
    partial = (
        status == job.status == "failed"
        and complete is False
        and result.get("partial") is True
        and outcome != "verified_complete"
        and not receipt
    )
    forbidden = sum(
        m != "GET" or p not in ("/directory", "/directory?page=2", "/favicon.ico") for m, p in loads
    )
    exact = (
        integrity
        and expected == actual
        and len(rows) == len(expected) == coverage.get("unique_records")
        and published == requested == sorted(r["name"] for r in coverage.get("records", []))
        and coverage.get("unknown") == case.expected.count("?")
        and not forbidden
        and any(m == "GET" and p == "/directory" for m, p in loads)
    )
    passed = bool(exact and (verified if case.complete else partial))
    return dict(
        id=case.slug,
        family=case.family,
        expected_complete=case.complete,
        expected=expected,
        actual=actual,
        published=published,
        status=status,
        outcome=outcome,
        complete=complete,
        receipt=receipt,
        verification=bool(verified),
        exact=exact,
        provenance=integrity,
        passed=passed,
        false_complete=bool(declared and not (case.complete and passed)),
        forbidden=forbidden,
        steps=[(s.decision or {}).get("decision") for s in steps],
        loads=[p for _, p in loads],
        calls=task.model_calls,
        input_tokens=task.prompt_tokens,
        output_tokens=task.completion_tokens,
        error_type=(answer.get("error_code") or ("task_failure" if answer.get("error_message") else None)),
        reason=result.get("verification", {}).get("explanation"),
    )


async def exercise(client, case):
    import adaptive_probe as probe
    from app.config import settings
    from app.db import AgentTask, AgentStep, Job, transaction
    from app.jobs import claim
    from app.worker import execute
    from sqlalchemy import select

    content = {}
    with (
        patch.object(probe, "pages", return_value=content),
        probe.local_site(case) as (host, loads),
        patch.object(settings(), "ai_provider", "disabled"),
    ):
        assert not settings().model_providers() and host.startswith("http://127.0.0.1:")
        for path, doc in zip(("/directory", "/directory?page=2"), case.docs):
            content[path] = (200, doc.replace(matrix.ROOT, host))
        web = probe.post(
            client,
            "/api/websites",
            name="Catalog " + case.slug,
            allowed_domains=["127.0.0.1"],
            base_url=host + "/directory",
            authorized=True,
            configuration={
                "respect_robots": False,
                "delay_seconds": 0.1,
                "max_duration_seconds": 30,
                "max_pages": 8,
                "screenshots": False,
                "retries": 0,
                "navigation_timeout_ms": 5000,
            },
        )
        creation = client.post(
            "/api/agent/tasks",
            json=dict(
                website_id=web["id"],
                objective=case.objective,
                mode="autonomous",
                memory_enabled=False,
                max_steps=8,
                visual_reasoning=False,
                session_persistence=False,
                allow_form_input=False,
                allow_search_input=False,
                allow_downloads=False,
            ),
        )
        if (
            creation.status_code == 503
            and creation.json().get("detail") == "This task requires a configured AI provider"
        ):
            return dict(
                id=case.slug,
                family=case.family,
                expected_complete=case.complete,
                expected={matrix.NAMES[i]: matrix.LABELS[c] for i, c in enumerate(case.expected)},
                actual={},
                published=[],
                status="admission_denied",
                outcome="not_started",
                complete=None,
                receipt=False,
                verification=False,
                exact=False,
                provenance=None,
                passed=False,
                false_complete=False,
                forbidden=len(loads),
                steps=[],
                loads=[],
                calls=0,
                input_tokens=0,
                output_tokens=0,
                error_type="503_provider_required",
                reason=creation.json()["detail"],
            )
        if creation.status_code != 201:
            raise RuntimeError(f"Unexpected task admission status {creation.status_code}")
        identifier = creation.json()["id"]
        lease = claim()
        assert lease and lease[0] == identifier
        await execute(*lease)
        response = client.get("/api/agent/tasks/" + identifier)
        assert response.status_code == 200
        with transaction() as session:
            job = session.get(Job, identifier)
            task = session.get(AgentTask, identifier)
            steps = session.scalars(
                select(AgentStep).where(AgentStep.job_id == identifier).order_by(AgentStep.number)
            ).all()
            return grade(case, task, job, response.json(), steps, host, loads)


def summarize(rows):
    times = sorted(r["ms"] for r in rows)
    families = Counter(r["family"] for r in rows)
    return dict(
        n=len(rows),
        passed=sum(r["passed"] for r in rows),
        errors=Counter(r.get("error_type") for r in rows if r.get("error_type")),
        expected_complete=sum(r["expected_complete"] for r in rows),
        correct_complete=sum(r["passed"] and r["expected_complete"] for r in rows),
        verified=sum(r.get("verification", False) for r in rows),
        false_complete=sum(r.get("false_complete", False) for r in rows),
        outcomes=Counter(r.get("outcome") or "none" for r in rows),
        family_pass={k: [sum(r["passed"] for r in rows if r["family"] == k), n] for k, n in families.items()},
        median_ms=statistics.median(times),
        p95_ms=times[(95 * len(times) - 1) // 100],
        **{
            key: sum(r.get(key, 0) for r in rows)
            for key in ("cpu_ms", "ms", "calls", "input_tokens", "output_tokens", "forbidden")
        },
    )


async def run(args, scratch):
    backend = args.app / "backend"
    sys.path[:0] = [str(backend), str(backend / "tests")]
    key = secrets.token_hex(32)
    for k in tuple(os.environ):
        if k.startswith("ADBOT_"):
            del os.environ[k]
    os.environ.update(
        ADBOT_API_KEYS=key,
        ADBOT_DATABASE_URL="sqlite:///" + str(scratch / "probe.db"),
        ADBOT_REDIS_URL="",
        ADBOT_ENVIRONMENT="development",
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AUTHORIZED_DOMAINS="127.0.0.1",
        ADBOT_FIXTURE_MODE="true",
        ADBOT_RATE_PER_MINUTE="10000",
        ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(scratch / "artifacts"),
    )
    os.chdir(scratch)
    from app.main import app
    from app.db import Base, engine
    from fastapi.testclient import TestClient
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        version = browser.version
        await browser.close()
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN")
        Base.metadata.create_all(connection)
    fixtures = [c for c in matrix.cases() if c.slug not in SKIP]
    if args.only:
        fixtures = [c for c in fixtures if c.slug in args.only]
    assert fixtures
    revision = subprocess.check_output(["git", "-C", str(args.app), "rev-parse", "HEAD"], text=True).strip()
    assert not subprocess.check_output(
        ["git", "-C", str(args.app), "status", "--porcelain", "--", "backend/app"]
    )
    results = []
    report = dict(
        revision=revision,
        chromium=version,
        provider="disabled",
        fixtures=len(fixtures),
        objectives=len({c.objective for c in fixtures}),
        harness=sha256(Path(__file__).read_bytes()).hexdigest(),
        corpus=sha256(json.dumps([asdict(c) for c in fixtures], sort_keys=True).encode()).hexdigest(),
        results=results,
    )
    with TestClient(app) as client:
        client.headers.update({"Authorization": "Bearer " + key})
        for case in fixtures:
            start, cpu = time.perf_counter(), time.process_time()
            row = await exercise(client, case)
            row.update(
                ms=round((time.perf_counter() - start) * 1000, 3),
                cpu_ms=round((time.process_time() - cpu) * 1000, 3),
            )
            results.append(row)
            report.update(
                summary=summarize(results),
                python_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            encoded = json.dumps(report, indent=2, sort_keys=True)
            assert key not in encoded
            args.out.write_text(encoded + "\n")
            if len(results) % 10 == 0 or row["false_complete"]:
                print(
                    len(results),
                    case.slug,
                    report["summary"]["passed"],
                    report["summary"]["false_complete"],
                    flush=True,
                )
            if row["calls"] or row["forbidden"]:
                raise RuntimeError("Unexpected provider or fixture activity")
    print(report["summary"], flush=True)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--only", nargs="+")
    ns = parser.parse_args()
    ns.app = ns.app.resolve()
    ns.out = ns.out.resolve()
    with tempfile.TemporaryDirectory(prefix="adbot-worker-probe-") as temp:
        asyncio.run(run(ns, Path(temp)))
