"""Cancel requests around real local ledger commits. Every outbound request is mocked."""
import asyncio

import httpx
import pytest

from app import concurrency
from app.agent import runner as agent
from app.agent.model import ModelClient
from app.browser import Runner
from app.db import AgentTask, ExtractionRun, Job, ResearchTask, transaction
from app.extraction import service as extraction
from app.jobs import claim
from app.research import runner as research_worker
from test_extraction import setup_dataset
from test_provider_controls import chain, cloud, controlled, shared  # noqa: F401
from test_provider_reliability import Reply, provider, reply, simulate  # noqa: F401
from test_research import API, research  # noqa: F401
from test_research_recovery import engine


async def cancel_twice(owner):
    owner.cancel()
    await asyncio.sleep(0)
    owner.cancel()
    await asyncio.sleep(0)


@pytest.mark.parametrize("stage,status,wire,tokens", [
    ("reserve", 200, 0, (0, 0)),
    ("admit", 200, 0, (0, 0)),
    ("settle", 200, 1, (20, 10)),
    ("settle", 422, 1, (0, 0)),
    ("charge", 200, 1, (20, 10)),
    ("charge", 422, 1, (0, 0)),
])
async def test_cancellation_after_committed_receipt(controlled, monkeypatch, stage, status, wire, tokens):  # noqa: F811
    runner, config = controlled
    execute = concurrency.database_call
    phases = []

    async def interrupt(action, *args, **kwargs):
        result = await execute(action, *args, **kwargs)
        phase = action.__name__
        if action == runner.account:
            phase = "admit" if args[3] else "charge"
        phases.append(phase)
        if phase == stage:
            await cancel_twice(request)
        return result

    calls = simulate(monkeypatch, reply() if status == 200 else httpx.Response(status), reply())
    monkeypatch.setattr(concurrency, "database_call", interrupt)
    monkeypatch.setattr(agent, "database_call", interrupt)
    request = asyncio.create_task(runner.ask_model("route", {}, Reply))
    with pytest.raises(asyncio.CancelledError):
        await request
    assert phases.count(stage) == 1 and len(calls) == wire
    assert shared(config) == (wire, sum(tokens)) and shared(config, True) == (0, 0)
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert (task.prompt_tokens, task.completion_tokens) == tokens
        # Completed task admissions still consume the task's call allowance.
        assert task.model_calls == phases.count("admit") == phases.count("charge") == int(stage != "reserve")


@pytest.mark.parametrize("fault", ["unknown_receipt", "lease_loss", "sql_timeout"])
async def test_canceled_admission_never_replays_an_uncertain_write(controlled, monkeypatch, fault):  # noqa: F811
    runner, config = controlled
    execute = concurrency.database_call
    attempted = []

    async def interrupt(action, *args, **kwargs):
        if action != runner.account:
            return await execute(action, *args, **kwargs)
        attempted.append(args[:2])
        if not args[3] and fault == "sql_timeout":
            raise TimeoutError
        result = await execute(action, *args, **kwargs)
        if args[3]:
            if fault == "lease_loss":
                with transaction() as session:
                    session.get(Job, runner.id).lease_token = "reassigned"
            await cancel_twice(request)
            if fault == "unknown_receipt":
                raise TimeoutError
        return result

    calls = simulate(monkeypatch)
    monkeypatch.setattr(agent, "database_call", interrupt)
    request = asyncio.create_task(runner.ask_model("verify", {}, Reply))
    with pytest.raises(asyncio.CancelledError):
        await request
    assert not calls and shared(config) == (0, 0)
    assert attempted[1:] == ([] if fault == "unknown_receipt" else [(0, 0)])
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert task.model_calls == 1 and (task.prompt_tokens, task.completion_tokens) == attempted[0]


@pytest.mark.parametrize("reserve", [True, False])
async def test_custom_callback_is_cancelable_even_without_a_receipt(provider, monkeypatch, reserve):  # noqa: F811
    started = asyncio.Event()
    release = asyncio.Event()
    attempts = []

    async def unbounded(*args):
        attempts.append(args[3])
        if args[3] == reserve:
            started.set()
            await release.wait()
        return args[:2]

    calls = simulate(monkeypatch, reply())
    request = asyncio.create_task(ModelClient().request("route", {}, Reply, unbounded))
    try:
        await asyncio.wait_for(started.wait(), 3)
        request.cancel()
        done, _ = await asyncio.wait([request], timeout=2)
        assert done == {request}
    finally:
        release.set()
        await asyncio.gather(request, return_exceptions=True)
    assert request.cancelled() and attempts == ([True] if reserve else [True, False])
    assert len(calls) == int(not reserve)
    assert shared(provider) == ((0, 0) if reserve else (1, 30))


async def test_research_refunds_canceled_admission_and_local_tally(client, research, provider, monkeypatch):  # noqa: F811
    query = client.post(API + "/query", json={"question": "Calculate 2 + 2", "mode": "direct"}).json()
    runner = research_worker.ResearchRunner(*claim())
    instance = engine(charge=runner.charge)
    instance.model = ModelClient()
    execute = concurrency.database_call

    async def interrupt(action, *args, **kwargs):
        result = await execute(action, *args, **kwargs)
        if action == runner.record_usage and args[0].get("model_calls"):
            await cancel_twice(request)
        return result

    calls = simulate(monkeypatch)
    monkeypatch.setattr(research_worker, "database_call", interrupt)
    request = asyncio.create_task(instance.ask("research_direct", "Answer concisely.", Reply, {}))
    with pytest.raises(asyncio.CancelledError):
        await request
    assert not calls and shared(provider) == (0, 0)
    assert instance.token_count == 0 and instance.metrics["model_calls"] == 1
    with transaction() as session:
        durable = session.get(ResearchTask, query["id"]).usage
        assert durable == {"tokens_charged": 0, "model_calls": 1}
        assert runner.usage["tokens_charged"] == durable["tokens_charged"]


async def test_extraction_refunds_canceled_admission(client, target, provider, monkeypatch):  # noqa: F811
    _, dataset = setup_dataset(client, target, {"ai_fallback": True})
    client.post(f"/api/extraction/datasets/{dataset['id']}/run")
    runner = Runner(*claim())
    runner.extraction_source = "https://example.org/catalog"
    options = runner.snapshot["extraction"]
    execute = concurrency.database_call

    async def interrupt(action, *args, **kwargs):
        result = await execute(action, *args, **kwargs)
        if action.__name__ == "account" and args[3]:
            await cancel_twice(request)
        return result

    calls = simulate(monkeypatch)
    monkeypatch.setattr(extraction, "database_call", interrupt)
    request = asyncio.create_task(extraction.enrich(
        runner, options["definition"], {}, "One observed item.", options["options"],
    ))
    with pytest.raises(asyncio.CancelledError):
        await request
    assert not calls and shared(provider) == (0, 0)
    with transaction() as session:
        assert session.get(ExtractionRun, runner.id).usage["tokens"] == 0
