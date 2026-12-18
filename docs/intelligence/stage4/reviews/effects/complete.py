"""Final worker replay under a simulated optimistic verifier and truthful exact citations."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import AsyncMock, patch
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks


async def run(port):
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.contracts import TaskInput, Decision
    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, Base, Job, Website, engine, transaction
    from app.schemas import TargetConfig
    from app.worker import execute
    try:
        from app.agent import effects
    except ImportError:
        effects = None

    Base.metadata.create_all(engine)
    url = f"http://127.0.0.1:{port}/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for trial in [row for row in clicks.trials if row.objective == clicks.registration] + [
            clicks.Trial("negative_partial", clicks.registration, response="Registration received. Confirmation failed. Nothing was saved.", expected_posts=1),
            clicks.Trial("not_success", clicks.registration, response="Registration unsuccessful.", expected="successful", expected_posts=1),
            clicks.Trial("generic_content", clicks.registration, response="Welcome. Browse documentation here.", expected="Welcome", expected_posts=1),
        ]:
            if len(sys.argv) > 2 and trial.name not in sys.argv[2:]:
                continue
            clicks.trial = trial
            clicks.counts.clear()
            cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=60).model_dump()
            token = secrets.token_hex(14)
            with transaction() as s:
                site = Website(name="Trial", owner="user", base_url=url, allowed_domains=["127.0.0.1"], configuration=cfg)
                s.add(site)
                s.flush()
                job = Job(owner="user", website_id=site.id, job_type="agent", status="running", lease_token=token,
                          lease_until=time.time()+60, started_at=time.time(),
                          snapshot={"base_url": url, "configuration": cfg, "allowed_domains": site.allowed_domains})
                s.add(job)
                s.flush()
                job_id = job.id
                opts = TaskInput(website_id=site.id, objective=trial.objective, mode="autonomous", max_steps=7,
                                 max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                 session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                s.add(AgentTask(job_id=job_id, objective=trial.objective, mode="autonomous", options=opts))
            ctx = await browser.new_context(service_workers="block")
            page = await ctx.new_page()
            decisions = []
            async def task_run(r):
                r.screenshot = AsyncMock(return_value=None)
                async def fake(kind, payload, schema, observation=None, **kwargs):
                    if kind == "plan":
                        return schema.model_validate(payload["seed_plan"])
                    if kind == "verify":
                        return schema(complete=True, explanation="Synthetic optimistic evaluator", checks=[dict(
                            criterion=k, met=True, evidence_ids=[e["id"] for e in payload["evidence"]]
                        ) for k in payload["success_criteria"]])
                    if kind != "decide":
                        raise ValueError("Unsupported simulation phase")
                    common = dict(observation="Current button or content", confidence=1, reason="Inspect result",
                                  expected_result="Registration confirmation")
                    if not decisions:
                        action = Decision(decision="CLICK", target={"element_id": next(
                            e["element_id"] for e in observation["elements"] if e["role"] == "button"
                        )}, expected_text=trial.expected, **common)
                    elif not r.memory["evidence"] and trial.response in observation["text"]:
                        action = Decision(decision="EXTRACT", text=trial.response, **common)
                    elif r.memory["evidence"]:
                        action = Decision(decision="COMPLETE", claims=[{
                            "text": e["quote"], "evidence_ids": [e["id"]]} for e in r.memory["evidence"]], **common)
                    else:
                        action = Decision(decision="FAIL", text="No result", **common)
                    decisions.append(action.decision)
                    return action
                r.ask_model = fake
                await r.execute_page(page, ctx)
            with patch.object(AgentRunner, "run", task_run):
                await execute(job_id, token)
            with transaction() as s:
                job = s.get(Job, job_id)
                task = s.get(AgentTask, job_id)
                steps = s.scalars(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number)).all()
                summary = effects.summary(job.execution_state) if effects else {}
                validator = effects.check_receipts(s, job, task) if effects else None
                record = {
                    "case": trial.name, "post_count": clicks.counts["POST"], "actions": decisions,
                    "steps": [row.status for row in steps], "expected_posts": trial.expected_posts,
                    "job_status": job.status, "confirmed": summary.get("confirmed"),
                    "expected_confirmation": int(trial.expected_confirmation), "receipt_validator": validator,
                    "uncertain": summary.get("uncertain"), "published": task.result.get("verification", {}).get("complete") is True,
                    "outcome": job.execution_state.get("objective_outcome",{}).get("outcome"),
                }
                print(json.dumps(record, sort_keys=True), flush=True)
                if os.getenv("DEBUG_TRIAL"):
                    print(trial.name, job.error_message, [(s.outcome.get("cause") or s.outcome.get("error") or "")[:120] for s in steps], file=sys.stderr)
            await ctx.close()
        await browser.close()
    engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), clicks.Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

