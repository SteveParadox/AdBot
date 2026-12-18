"""Inject operator actions after a real completion checkpoint, with no browser."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import worker
from app.agent import claim_review, effects, publication
from app.agent.contracts import Decision, Verification
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentMemory, AgentStep, AgentTask, AutomationControl, AutomationEvent, Job, Lease, Website, transaction
from app.jobs import claim
from test_agent import new_task


GOAL = "Verify the price of the amber lamp."
QUOTE = "The amber lamp costs €36."


@pytest.fixture
def start(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    monkeypatch.setattr(settings(), "browser_session_persistence", False)
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)

    def enqueue(objective=GOAL, *, manual=False, **options):
        task = new_task(client, target, objective, mode="autonomous", **options)
        if manual:
            with transaction() as session:
                session.merge(AutomationControl(id=1, policy={"enabled": False}))
                session.get(Job, task["id"]).manual_release = True
        active = claim()
        assert active[0] == task["id"]
        return active

    return enqueue


async def complete(runner, quote=QUOTE):
    url = runner.snapshot["base_url"]
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=url), tabs={}, active="main")
    runner.memory["execution_route"] = {"name": "general"}
    runner.memory["evidence"] = [{"id": "proof", "url": url, "step_id": 1, "quote": quote}]

    async def verify(kind, payload, schema, **kwargs):
        assert kind == "verify"
        return Verification(complete=True, explanation="Checked the observed source", checks=[
            {"criterion": item, "met": True, "evidence_ids": ["proof"]} for item in payload["success_criteria"]
        ])

    runner.ask_model = verify
    await runner.prepare_plan({"url": url, "title": "Receipt", "headings": []}, deterministic=True)
    decision = Decision(decision="COMPLETE", observation=quote, expected_result="Verified value",
                        reason="Confirm the observation", confidence=1,
                        claims=[{"text": quote, "evidence_ids": ["proof"]}])
    result = await runner.complete(decision)
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    await runner.checkpoint(runner.controller)
    runner.verified_result = result


def snapshot(job_id):
    with transaction() as session:
        job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
        emissions = list(session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == job_id)))
        return job.status, bool(task.result), emissions, job.execution_state


async def test_manually_released_job_keeps_its_authorized_tighter_limits(start, monkeypatch):
    job_id, token = start(manual=True)

    async def run(runner):
        # A resolved strategy is allowed to narrow the envelope while keeping
        # the immutable submitted options. Both runtime and SQL must agree.
        envelope = {**runner.memory["adaptive_budget"], "max_steps": 4, "max_tokens": 5000}
        runner.options.update(max_steps=4, max_tokens=5000)
        runner.memory["adaptive_budget"] = envelope
        with transaction() as session:
            task = session.get(AgentTask, job_id)
            task.memory = {**task.memory, "adaptive_budget": envelope}
        await complete(runner)

    monkeypatch.setattr(AgentRunner, "run", run)
    await worker.execute(job_id, token)
    assert snapshot(job_id)[:2] == ("completed", True)


@pytest.mark.parametrize("stage", ["prepare_plan", "checkpoint"])
async def test_checkpoint_cannot_undo_a_newer_durable_envelope(start, monkeypatch, stage):
    job_id, token = start()
    reached = []
    original = getattr(AgentRunner, stage)

    async def stale(runner, *args, **kwargs):
        if stage == "prepare_plan" or "completion_digest" in runner.memory:
            with transaction() as session:
                task = session.get(AgentTask, job_id)
                task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": 1}}
            reached.append(True)
        await original(runner, *args, **kwargs)

    monkeypatch.setattr(AgentRunner, "run", complete)
    monkeypatch.setattr(AgentRunner, stage, stale)
    await worker.execute(job_id, token)
    assert reached == [True] and snapshot(job_id)[:2] == ("failed", False)
    with transaction() as session:
        saved = session.get(AgentTask, job_id).memory
        assert saved["adaptive_budget"]["deadline"] == 1 and "completion_digest" not in saved


@pytest.mark.parametrize("expired", ["budget", "lease"])
async def test_final_transaction_rolls_back_when_storage_waits_past_expiry(start, monkeypatch, expired):
    job_id, token = start(memory_enabled=True)
    clock = SimpleNamespace(time=time.time)
    monkeypatch.setattr(publication, "time", clock)
    reached = []

    def store(session, job, task):
        # Advance the fence clock while late writes are still in this SQL
        # transaction. No policy, approval or lease gets extended.
        assert task.result and task.result["verification"]["complete"]
        session.add(AgentMemory(owner=job.owner, website_id=job.website_id, source_job_id=job.id,
                                objective=task.objective, content={}, expires_at=time.time() + 600))
        limit = job.lease_until if expired == "lease" else task.memory["adaptive_budget"]["deadline"]
        clock.time = lambda: limit + .1
        reached.append(True)

    monkeypatch.setattr("app.agent.memory.save_memory", store)
    monkeypatch.setattr(AgentRunner, "run", complete)
    await worker.execute(job_id, token)
    assert reached == [True]
    status, published, events, _ = snapshot(job_id)
    assert status == ("running" if expired == "lease" else "failed")
    assert not published and "goal_verified" not in events and "completed" not in events
    with transaction() as session:
        assert not session.scalar(select(AgentMemory).where(AgentMemory.source_job_id == job_id))


@pytest.mark.parametrize("replacement", [False, True])
async def test_early_loss_of_execution_slot_fences_the_parent_before_publication(start, monkeypatch, replacement):
    job_id, token = start()
    slot = "execution:" + job_id

    async def run(runner):
        await complete(runner)
        with transaction() as session:
            lease = session.get(Lease, slot)
            if replacement:
                lease.token = "replacement"
            else:
                lease.expires_at = 0

    monkeypatch.setattr(AgentRunner, "run", run)
    await worker.execute(job_id, token)
    _, published, events, _ = snapshot(job_id)
    assert not published and "goal_verified" not in events
    with transaction() as session:
        assert session.get(Job, job_id).lease_until == 0
        if replacement:
            lease = session.get(Lease, slot)
            assert lease.token == "replacement" and lease.expires_at > time.time()


@pytest.mark.parametrize("change", [
    "disable_agent", "disable_site", "emergency_stop", "pending", "waiting", "objective", "mode",
    "options", "owner", "site_owner", "snapshot", "body_hash", "deadline", "budget", "calls", "steps",
    "tokens", "runtime_options", "runtime_scope",
])
async def test_durable_revocation_cannot_publish_completed_or_partial_results(start, monkeypatch, change):
    job_id, token = start()
    completed = []

    async def run(runner):
        await complete(runner)
        completed.append(runner.verified_result["verification"]["complete"])
        with transaction() as session:
            job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
            task.memory = {**task.memory, "research_partial": {"partial": True, "claims": [{"text": QUOTE}]}}
            if change == "disable_agent":
                session.merge(AutomationControl(id=1, policy={"disabled": ["agent"]}))
            elif change == "disable_site":
                session.merge(AutomationControl(id=1, policy={"disabled_websites": [job.website_id]}))
            elif change == "emergency_stop":
                session.merge(AutomationControl(id=1, policy={"emergency_stop": True}))
            elif change == "pending":
                task.pending_step_id = 12
            elif change == "waiting":
                session.add(AgentStep(job_id=job_id, number=1, status="waiting_user", observation={}))
            elif change == "objective":
                task.objective = "Verify a different item."
            elif change == "mode":
                task.mode = "supervised"
            elif change == "options":
                task.options = {**task.options, "success_criteria": ["Read any price."]}
            elif change == "owner":
                job.owner = "unrelated"
            elif change == "site_owner":
                session.get(Website, job.website_id).owner = "unrelated"
            elif change == "snapshot":
                job.snapshot = {**job.snapshot, "allowed_domains": ["other.invalid"]}
            elif change == "body_hash":
                job.payload_hash = "0" * 64
            elif change in {"deadline", "budget"}:
                limits = {**task.memory["adaptive_budget"]}
                if change == "deadline":
                    limits["deadline"] = 1
                else:
                    limits["max_tokens"] += 1
                task.memory = {**task.memory, "adaptive_budget": limits}
            elif change == "calls":
                task.model_calls = task.memory["adaptive_budget"]["max_model_calls"] + 1
            elif change == "steps":
                job.execution_state = {**job.execution_state, "observed_steps": runner.options["max_steps"] + 1}
            elif change == "tokens":
                task.prompt_tokens = runner.options["max_tokens"] + 1
            elif change == "runtime_options":
                runner.options["allow_form_input"] = True
            elif change == "runtime_scope":
                runner.memory_namespace = "unrelated"

    monkeypatch.setattr(AgentRunner, "run", run)
    await worker.execute(job_id, token)
    status, published, emissions, state = snapshot(job_id)
    assert completed == [True]
    assert status in {"cancelled", "failed"} and not published
    assert "goal_verified" not in emissions and state["objective_outcome"]["outcome"] != "verified_complete"
    with transaction() as session:
        assert not session.scalar(select(AgentMemory).where(AgentMemory.source_job_id == job_id))


async def wait_paused(job_id, token):
    async with asyncio.timeout(5):
        while snapshot(job_id)[0] != "paused":
            await asyncio.sleep(.02)
    with transaction() as session:
        job = session.get(Job, job_id)
        assert not job.completed_at and job.lease_token == token and job.lease_until > time.time()
        execution = session.get(Lease, "execution:" + job_id)
        assert execution.token == token and execution.expires_at > time.time()
        assert not session.get(AgentTask, job_id).result
    assert "goal_verified" not in snapshot(job_id)[2]


@pytest.mark.parametrize("policy", ["paused", "disabled", "reenabled", "escalated", "opt_out"])
async def test_narrowed_memory_is_stable_across_dispatch_and_publication(start, client, monkeypatch, policy):
    requested = policy != "opt_out"
    job_id, token = start(memory_enabled=requested)
    if policy == "paused":
        assert client.post(f"/api/jobs/{job_id}/pause").status_code == 200
    elif requested:
        monkeypatch.setattr(settings(), "agent_memory_enabled", False)
    observed = []

    async def run(runner):
        observed.append((runner.options["memory_enabled"], len(runner.hints)))
        await complete(runner)
        if policy in {"reenabled", "escalated"}:
            monkeypatch.setattr(settings(), "agent_memory_enabled", True)
        if policy in {"escalated", "opt_out"}:
            runner.options["memory_enabled"] = True

    monkeypatch.setattr(AgentRunner, "run", run)
    running = asyncio.create_task(worker.execute(job_id, token))
    if policy == "paused":
        await wait_paused(job_id, token)
        assert not observed
        assert client.post(f"/api/jobs/{job_id}/resume").status_code == 200
    await running
    assert observed == [(False, 0)]
    status, published, events, _ = snapshot(job_id)
    expected = policy not in {"escalated", "opt_out"}
    assert status == ("completed" if expected else "failed")
    assert published is expected and ("goal_verified" in events) is expected
    with transaction() as session:
        assert session.get(AgentTask, job_id).options["memory_enabled"] is requested
        assert not session.scalar(select(AgentMemory.id))


@pytest.mark.parametrize("approval_revoked", [False, True])
async def test_paused_write_rechecks_the_original_receipt_and_never_redispatches(start, client, monkeypatch, approval_revoked):
    # Exercise the actual single-use SQL receipt. No HTTP request is sent.
    from test_effect_receipts import REQUEST, setup_step, reserve, commit

    job_id, token = start(REQUEST, allow_form_input=True)
    attempts = []

    async def run(runner):
        step_id = setup_step(job_id)
        attempts.append(step_id)
        live = job_id, token, step_id
        commit(live, reserve(live))
        await complete(runner, "Registration received.")
        with transaction() as session:
            session.get(Job, job_id).pause_requested = True

    monkeypatch.setattr(AgentRunner, "run", run)
    execution = asyncio.create_task(worker.execute(job_id, token))
    try:
        await wait_paused(job_id, token)
        # Duplicate delivery of an active claim cannot relaunch the browser.
        await asyncio.wait_for(worker.execute(job_id, token), 2)
        if approval_revoked:
            with transaction() as session:
                session.get(AgentStep, attempts[0]).approved = False
        assert client.post(f"/api/jobs/{job_id}/resume").is_success
        await asyncio.wait_for(execution, 5)
    finally:
        execution.cancel()
        await asyncio.gather(execution, return_exceptions=True)
    status, published, events, state = snapshot(job_id)
    assert len(attempts) == 1 and effects.summary(state)["confirmed"] == 1
    assert published != approval_revoked
    assert status == ("failed" if approval_revoked else "completed")
    assert events.count("goal_verified") == int(published)


@pytest.mark.parametrize("global_pause", [False, True])
@pytest.mark.parametrize("change", ["resume", "cancel", "disabled", "expired", "lost_lease"])
async def test_late_pause_defers_only_publication(start, client, monkeypatch, global_pause, change):
    job_id, token = start()
    runs = []

    async def run(runner):
        runs.append(runner.id)
        await complete(runner)
        with transaction() as session:
            if global_pause:
                session.merge(AutomationControl(id=1, policy={"paused": True}))
            else:
                session.get(Job, job_id).pause_requested = True

    monkeypatch.setattr(AgentRunner, "run", run)
    execution = asyncio.create_task(worker.execute(job_id, token))
    try:
        await wait_paused(job_id, token)
        if change == "cancel":
            assert client.post(f"/api/jobs/{job_id}/cancel").is_success
        elif change == "resume" and not global_pause:
            assert client.post(f"/api/jobs/{job_id}/resume").is_success
        else:
            with transaction() as session:
                if change == "disabled":
                    session.merge(AutomationControl(id=1, policy={"disabled": ["agent"]}))
                elif change == "expired":
                    task = session.get(AgentTask, job_id)
                    task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": 1}}
                elif change == "lost_lease":
                    session.get(Job, job_id).lease_until = 0
                else:
                    session.get(AutomationControl, 1).policy = {"paused": False}
        await asyncio.wait_for(execution, 5)
    finally:
        execution.cancel()
        await asyncio.gather(execution, return_exceptions=True)
    status, published, events, _ = snapshot(job_id)
    assert runs == [job_id] and events.count("paused") == 1
    assert status == {"resume": "completed", "cancel": "cancelled", "disabled": "cancelled",
                      "expired": "failed", "lost_lease": "paused"}[change]
    assert published == (change == "resume")
    assert events.count("goal_verified") == int(published)


@pytest.mark.parametrize("during", [False, True])
async def test_operator_cancellation_while_admitting_or_consuming_approval_releases_the_job(start, monkeypatch, during):
    job_id, token = start()
    original = worker.database_call
    polled = asyncio.Event()
    interrupted = []

    async def control(function, *args, **kwargs):
        result = await original(function, *args, **kwargs)
        if function.__name__ == "control_state":
            polled.set()
        return result

    async def cancel(function, *args, **kwargs):
        if function.__name__ == ("consume_review" if during else "request_review"):
            with transaction() as session:
                session.get(Job, job_id).cancel_requested = True
            interrupted.append(function.__name__)
        return await original(function, *args, **kwargs)

    async def run(runner):
        await asyncio.wait_for(polled.wait(), 2)
        decision = Decision(decision="ASK_USER", text="Which finish?", observation="Two options",
                            reason="Select a finish", expected_result="A finish", confidence=1)
        with transaction() as session:
            step = AgentStep(job_id=job_id, number=1, observation={}, decision=decision.model_dump())
            session.add(step)
            session.flush()
            step_id = step.id
        await runner.review(step_id, decision, SimpleNamespace(needs_review=lambda *_: True), {})

    monkeypatch.setattr(AgentRunner, "run", run)
    monkeypatch.setattr(worker, "database_call", control)
    monkeypatch.setattr("app.agent.runner.database_call", cancel)
    await asyncio.wait_for(worker.execute(job_id, token), 5)
    assert len(interrupted) == 1
    with transaction() as session:
        job = session.get(Job, job_id)
        assert job.status == "cancelled" and job.lease_until == 0
        assert session.get(AgentTask, job_id).pending_step_id is None
        assert session.scalar(select(AgentStep.status).where(AgentStep.job_id == job_id)) == "cancelled"
        assert not session.scalar(select(Lease).where(Lease.token == token, Lease.expires_at > time.time()))
