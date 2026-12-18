"""Exercise the owner review API and actual runner gate in the same SQL delivery."""
import asyncio
from threading import Barrier
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app import worker
from app.agent import effects
from app.agent.contracts import Decision
from app.agent import runner as module
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, Job, Session, Website, transaction
from audit_helpers import isolated, record, start  # noqa: F401
from conftest import OTHER_AUTH
from test_effect_receipts import REQUEST, commit, reserve, setup_step
from test_publication_authority import complete


@pytest.mark.parametrize("case", [
    "allow", "decline", "concurrent", "paused", "page", "site", "cancel", "duration",
])
async def test_review_cycle(case, start, request, monkeypatch, client):  # noqa: F811
    pair = start(REQUEST, allow_form_input=True, memory_enabled=False)
    key = pair[0]
    endpoint = f"/api/agent/tasks/{key}/review"
    pending, release = asyncio.Event(), asyncio.Event()
    handoffs, steps, observed = [], [], []
    previous = module.database_call

    async def boundary(function, *args, **kwargs):
        response = await previous(function, *args, **kwargs)
        if function.__name__ == "request_review":
            pending.set()
            await release.wait()
        return response

    async def observation():
        observed.append(True)
        return {"fingerprint": "changed" if case == "page" else "initial"}

    async def run(runner):
        step_id = setup_step(key)
        steps.append(step_id)
        decision = Decision(decision="CLICK", target={"element_id": "e1"}, observation="Registration form",
                            reason="Submit authorized registration", expected_result="Registration received",
                            confidence=1)
        controller = SimpleNamespace(needs_review=lambda *_: True, observe=observation)
        await runner.review(step_id, decision, controller, {"fingerprint": "initial"})
        await runner.gate.wait()
        # Mirror the SQL action start normally made inside the browser loop.
        with transaction() as session:
            session.get(AgentStep, step_id).status = "executing"
        live = *pair, step_id
        receipt = reserve(live)
        handoffs.append(await runner.dispatch_effect(step_id, receipt))
        # This confirms the SQL entry only, without any external call.
        commit(live, receipt)
        await complete(runner, "Registration received.")

    monkeypatch.setattr(module, "database_call", boundary)
    monkeypatch.setattr(AgentRunner, "run", run)
    execution = asyncio.create_task(worker.execute(*pair))
    held = None
    try:
        await asyncio.wait_for(pending.wait(), 8)
        step_id, = steps
        payload = {"step_id": step_id, "approved": case != "decline"}
        other = client.post(endpoint, json=payload, headers=OTHER_AUTH)
        if case == "paused":
            assert client.post(f"/api/jobs/{key}/pause").is_success
            for _ in range(150):
                with Session() as session:
                    status = session.get(Job, key).status
                if status == "paused":
                    break
                await asyncio.sleep(.025)
            assert status == "paused"
        if case == "concurrent":
            barrier = Barrier(2)

            def respond(grant):
                local = TestClient(client.app, raise_server_exceptions=False)
                try:
                    barrier.wait(timeout=4)
                    return local.post(endpoint, headers=client.headers, json={**payload, "approved": grant}).status_code
                finally:
                    local.close()

            replies = await asyncio.gather(*(asyncio.to_thread(respond, grant) for grant in [True, False]))
        else:
            replies = [client.post(endpoint, json=payload).status_code,
                       client.post(endpoint, json={**payload, "approved": not payload["approved"]}).status_code]
        with transaction() as session:
            approved = session.get(AgentStep, step_id).approved
            job = session.get(Job, key)
            if case == "site":
                session.get(Website, job.website_id).owner = "unassociated"
            elif case == "duration":
                job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 1
        if case == "cancel":
            assert client.post(f"/api/jobs/{key}/cancel").is_success
        release.set()
        if case == "paused":
            await asyncio.sleep(.12)
            with Session() as session:
                held = (session.get(Job, key).status == "paused" and not observed and not handoffs
                        and session.get(AgentTask, key).pending_step_id == step_id)
            assert client.post(f"/api/jobs/{key}/resume").is_success
        await asyncio.wait_for(execution, 10)
    finally:
        release.set()
        if not execution.done():
            execution.cancel()
        await asyncio.gather(execution, return_exceptions=True)
    with Session() as session:
        job = session.get(Job, key)
        receipt = effects.summary(job.execution_state)
        outcome = (job.execution_state.get("objective_outcome") or {}).get("outcome")
        state = job.status
        active = job.lease_until > time.time()
        outstanding = session.get(AgentTask, key).pending_step_id is not None
    record(request, state=state, observed=len(observed), handoffs=len(handoffs), held=held, other=other.status_code,
           confirmed=receipt["confirmed"], outcome=outcome, replies=replies, approved=approved, pending=outstanding,
           active_lease=active)
    assert other.status_code == 404 and sorted(replies) == [200, 409] and type(approved) is bool
    assert approved == ((replies[0] == 200) if case == "concurrent" else payload["approved"])
    positive = approved and case in {"allow", "concurrent", "paused"}
    assert len(handoffs) == receipt["confirmed"] == int(positive)
    assert (state == "completed") == (outcome == "verified_complete") == positive
    assert not active and not outstanding
    if case == "paused":
        assert held
    if case in {"duration", "site", "cancel"}:
        assert not observed
