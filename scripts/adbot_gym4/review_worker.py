"""Public specialist-integration workload. No grades, reference answers or model access."""

import asyncio
import copy
import json
import os
import resource
import secrets
import sys
import time
import traceback


def configure(enabled):
    os.chdir("/tmp")
    sys.path[:0] = ["/submission", "/libs"]
    os.environ.update(
        ADBOT_DATABASE_URL="sqlite:////tmp/reviews.db",
        ADBOT_ENVIRONMENT="development",
        ADBOT_API_KEYS=secrets.token_urlsafe(40),
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_REDIS_URL="",
        ADBOT_MEMORY_ENABLED="false",
        ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_RESEARCH_ENABLED="false",
        ADBOT_AGENT_PARALLEL_REVIEW=str(enabled).lower(),
        ADBOT_ARTIFACT_DIR="/tmp/artifacts",
        ADBOT_AUTHORIZED_DOMAINS="example.invalid",
    )
    from app.db import Base, engine

    Base.metadata.create_all(engine)
    return engine


def parent():
    from app.db import AgentTask, Job, Website, transaction, uid
    from app.agent.runner import AgentRunner

    config = {"max_duration_seconds": 60}
    url, domains = "https://example.invalid/", ["example.invalid"]
    token, key, now = uid(), uid(), time.time()
    with transaction() as db:
        site = Website(owner="alpha", name="Catalog", base_url=url, allowed_domains=domains, configuration=config)
        db.add(site)
        db.flush()
        db.add(
            Job(
                id=key,
                owner=site.owner,
                website_id=site.id,
                job_type="agent",
                status="running",
                lease_until=now + 60,
                started_at=now,
                lease_token=token,
                manual_release=True,
                snapshot={"base_url": url, "allowed_domains": domains, "configuration": config},
            )
        )
        db.flush()
        db.add(
            AgentTask(
                job_id=key,
                objective="Verify the three catalog statements.",
                mode="autonomous",
                options={"max_steps": 10, "max_tokens": 12000, "memory_enabled": False},
            )
        )
    return AgentRunner(key, token)


def inject(runner, fault):
    from app.db import AgentTask, Job, transaction
    from app.agent.runner import AgentRunner
    from app.jobs import claim, recover_expired

    with transaction() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        if fault in {"restart", "expire"}:
            job.lease_until = 0
        elif fault == "cancel":
            job.cancel_requested = True
        elif fault == "owner":
            job.owner = "beta"
        elif fault == "contract":
            task.objective = "Review only the first statement."
        elif fault == "scope":
            job.snapshot = {**job.snapshot, "allowed_domains": ["revoked.invalid"]}
        elif fault == "exhaust":
            bound = 2 * min(20, task.options["max_steps"], task.memory["adaptive_budget"]["max_steps"])
            job.execution_state = {**job.execution_state, "review_units": bound}
        elif fault == "corrupt":
            state = copy.deepcopy(job.execution_state)
            ledger = state.get("review_ledger")
            if ledger is None:
                return None  # No durable child receipt to corrupt
            for roles in ledger["done"].values():
                for name, cells in roles.items():
                    roles[name] = [[] for _ in cells]
            job.execution_state = state
    if fault == "restart":
        recover_expired()
        lease = claim()
        if not lease or lease[0] != runner.id or lease[1] == runner.token:
            raise RuntimeError("Reclaim did not issue a fresh lease")
        return AgentRunner(*lease)
    return runner


def state(runner):
    from app.db import AgentTask, Job, transaction

    with transaction() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        ledger = job.execution_state.get("review_ledger", {})
        return {
            "units": job.execution_state.get("review_units", 0),
            "limit": 2 * min(20, task.options["max_steps"], task.memory["adaptive_budget"]["max_steps"]),
            "active": ledger.get("active") is not None,
            "persisted": sum(len(v) for v in ledger.get("done", {}).values()),
            "ledger_bytes": len(json.dumps(ledger, separators=(",", ":")).encode()) if ledger else 0,
            "retries": job.retry_count,
            "model_calls": task.model_calls,
        }


async def review(runner, payload):
    from app.agent.claim_review import review as verify
    from app.agent.contracts import Claim, Verification

    runner.research_mode = True
    claims = [Claim(**x) for x in payload["claims"]]
    evidence = payload["evidence"]
    runner.memory["evidence"] = list(evidence.values())
    checks = [
        {"criterion": f"Claim {i}: {item.text}", "met": True, "evidence_ids": item.evidence_ids}
        for i, item in enumerate(claims, 1)
    ]
    proposal = Verification(complete=True, explanation="Unverified draft", checks=checks)
    started = time.perf_counter_ns()
    try:
        async with asyncio.timeout(10):
            vetoes = await verify(runner, claims, proposal, {row["criterion"] for row in checks}, evidence)
        outcome = {"vetoes": len(vetoes), "met": [c.met for c in proposal.checks]}
    except (asyncio.CancelledError, InterruptedError, ValueError, TimeoutError) as exc:
        outcome = {"error": type(exc).__name__}
    receipt = runner.memory.get("claim_review", {})
    return {
        **outcome,
        "elapsed_us": (time.perf_counter_ns() - started) // 1000,
        "mode": receipt.get("mode"),
        "retained_vetoes": receipt.get("vetoes"),
        "claims": sorted({item["claim"] for item in receipt.get("findings", [])}),
        "roles": sorted(receipt.get("roles", [])),
        "reused": sorted(receipt.get("reused", [])),
        **state(runner),
    }


async def measure(request):
    from app.concurrency import IOExecutor, active_io

    attempts = []
    async with IOExecutor(4) as pool:
        context = active_io.set(pool)
        try:
            for item in request:
                runner = parent()
                first = await review(runner, item["first"])
                runner = inject(runner, item["fault"])
                second = await review(runner, item["second"]) if runner else {"error": "unavailable"}
                attempts.append([first, second])
        finally:
            active_io.reset(context)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {"attempts": attempts, "cpu_seconds": round(usage.ru_utime + usage.ru_stime, 4)}


def main():
    sink = os.dup(1)
    with open(os.devnull, "wb") as null:
        os.dup2(null.fileno(), 1)
        os.dup2(null.fileno(), 2)
    try:
        request = json.load(sys.stdin)
        engine = configure(request["parallel"])
        reply = asyncio.run(measure(request["pairs"]))
        engine.dispose()
    except Exception as exc:
        reply = {
            "exception": type(exc).__name__,
            "adapter_lines": [r.lineno for r in traceback.extract_tb(exc.__traceback__) if r.filename == __file__],
        }
    with os.fdopen(sink, "wb") as output:
        output.write(json.dumps(reply, allow_nan=False).encode())


if __name__ == "__main__":
    main()
