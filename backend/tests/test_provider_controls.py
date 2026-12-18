"""Lease, gate and accounting invariants for the job-level model consumers."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app.agent.model import ModelAccountingError, ModelCallBudgetExceeded, ModelProvidersUnavailable
from app.agent.runner import AgentRunner
from app.db import AgentTask, AutomationControl, Job, ProviderQuota, transaction
from app.jobs import claim
from app.provider_quota import identity
from test_agent import new_task
from test_cloud_failover import Reply, success
from test_reviewed_routing import chain, cloud, transport  # noqa: F401


@pytest.fixture
def controlled(client, target, chain):  # noqa: F811
    new_task(client, target)
    return AgentRunner(*claim()), chain


def shared(cfg, secondary=False):
    base = cfg.openrouter_base_url if secondary else cfg.groq_base_url
    secret = cfg.openrouter_api_key if secondary else cfg.groq_api_key
    with transaction() as session:
        row = session.get(ProviderQuota, identity(base, secret.get_secret_value()))
        return (row.requests, row.tokens) if row else (0, 0)


@pytest.mark.parametrize("stop", ["cancel", "emergency", "agent", "website"])
async def test_committed_stop_fences_new_admissions_but_settles_prior_work(controlled, stop, monkeypatch):
    runner, cfg = controlled
    prior = runner.account(21, 10, 0, True, {"purpose": "route"})
    with transaction() as session:
        job = session.get(Job, runner.id)
        if stop == "cancel":
            job.cancel_requested = True
        else:
            policy = {
                "emergency": {"emergency_stop": True},
                "agent": {"disabled": ["agent"]},
                "website": {"disabled_websites": [job.website_id]},
            }
            session.merge(AutomationControl(id=1, policy=policy[stop]))
    runner.account(9, 2, 1, False, prior)
    calls = transport(monkeypatch, success())
    with pytest.raises(asyncio.CancelledError):
        await runner.ask_model("route", {}, Reply)
    assert not calls and shared(cfg) == (0, 0)
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert (task.model_calls, task.prompt_tokens, task.completion_tokens) == (1, 9, 2)


@pytest.mark.parametrize("retry", ["peer", "schema"])
async def test_pause_does_not_hold_next_quota_or_repeat_the_first_attempt(controlled, retry, monkeypatch):
    runner, cfg = controlled
    calls = []
    original = httpx.AsyncClient
    pause_seen = asyncio.Event()
    wait = runner.gate.wait

    async def observe_pause():
        if not runner.gate.is_set():
            pause_seen.set()
        await wait()

    def respond(request):
        calls.append(request.url.host)
        if len(calls) == 1:
            with transaction() as session:
                job = session.get(Job, runner.id)
                job.pause_requested, job.status = True, "paused"
            runner.gate.clear()
            return (httpx.Response(422) if retry == "peer" else
                    httpx.Response(400, json={"error": {"message": "unsupported response_format"}}))
        return success()

    monkeypatch.setattr(runner.gate, "wait", observe_pause)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    pending = asyncio.create_task(runner.ask_model("route", {}, Reply))
    seen = asyncio.create_task(pause_seen.wait())
    try:
        await asyncio.wait([pending, seen], timeout=4, return_when=asyncio.FIRST_COMPLETED)
        assert pause_seen.is_set() and calls == ["groq.test"]
        assert shared(cfg) == (1, 0) and shared(cfg, True) == (0, 0)
        with transaction() as session:
            assert session.get(AgentTask, runner.id).model_calls == 1
            job = session.get(Job, runner.id)
            job.pause_requested, job.status = False, "running"
        runner.gate.set()
        assert (await asyncio.wait_for(pending, 4)).status == "ok"
        assert calls == ["groq.test", "openrouter.test" if retry == "peer" else "groq.test"]
    finally:
        seen.cancel()
        pending.cancel()
        await asyncio.gather(seen, pending, return_exceptions=True)


async def test_no_new_partial_verification_after_uncertain_accounting(controlled, monkeypatch):
    runner, _ = controlled
    runner.research_mode = True
    runner.controller = SimpleNamespace(tabs={}, active="t1")
    runner.memory["evidence"] = [{"id": "e", "quote": "Example only", "url": "https://source.test/"}]

    async def interrupted(*args):
        raise ModelAccountingError("Unknown debit")

    async def verification():
        pytest.fail("Uncertain accounting must not trigger an additional verification request")

    monkeypatch.setattr(runner, "execute_steps", interrupted)
    monkeypatch.setattr(runner, "verify_research_partial", verification)
    with pytest.raises(ModelAccountingError):
        await runner.execute_page(None, None)


async def test_failure_telemetry_survives_without_a_browser_checkpoint(controlled, monkeypatch):
    runner, _ = controlled
    failure = httpx.Response(422, json={"error": {"message": "untrusted rejection text"}})
    calls = transport(monkeypatch, failure, failure)
    with pytest.raises(ModelProvidersUnavailable):
        await runner.ask_model("route", {}, Reply, wait_for_provider=False)
    assert len(calls) == 2
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert len(task.memory["provider_failures"]) == task.model_calls == 2
        assert len(task.memory["model_usage"]) == 1
        assert "untrusted rejection text" not in json.dumps(task.memory)


@pytest.mark.parametrize("maximum,peers", [(2, 2), (6, 4)])
async def test_no_provider_wait_without_enough_call_capacity(controlled, monkeypatch, maximum, peers):
    runner, cfg = controlled
    if peers == 4:
        cfg.ai_provider_order = "groq,openrouter,google,nvidia"
    envelope = {**runner.memory["adaptive_budget"], "tier": "configured", "max_model_calls": maximum}
    runner.memory["adaptive_budget"] = envelope
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        task.memory = {**task.memory, "adaptive_budget": envelope}
    calls = transport(monkeypatch, *(httpx.Response(503) for _ in range(peers)))

    async def unexpected_wait(delay):
        pytest.fail("No further inference can be admitted")

    monkeypatch.setattr("app.agent.runner.asyncio", SimpleNamespace(
        sleep=unexpected_wait, timeout=asyncio.timeout, CancelledError=asyncio.CancelledError,
    ))
    with pytest.raises((ModelProvidersUnavailable, ModelCallBudgetExceeded)):
        await runner.ask_model("route", {}, Reply)
    assert len(calls) == peers
