"""Cancel requests around real local ledger commits. Every outbound request is mocked."""
import asyncio
import threading

import httpx
import pytest

from app import concurrency, provider_quota
from app.agent import model_accounting, runner as agent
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


@pytest.mark.parametrize("status", [200, 422])
@pytest.mark.parametrize("callback", ["immediate", "suspended", "unknown_sql"])
async def test_accounting_handoff_after_shared_sql_stop(provider, monkeypatch, status, callback):  # noqa: F811
    calls = simulate(monkeypatch, reply() if status == 200 else httpx.Response(status), reply())
    execute = concurrency.database_call
    release = asyncio.Event()
    settlements, after_wait, commits = [], [], []

    async def interrupt(action, *args, **kwargs):
        result = await execute(action, *args, **kwargs)
        if action is provider_quota.settle:
            commits.append(args[-1])
            await cancel_twice(request)
            if callback == "unknown_sql":
                raise TimeoutError
        return result

    async def account(prompt, completion, elapsed, reserve, receipt):
        if reserve:
            return "admitted"
        settlements.append((receipt, prompt, completion))
        if callback == "suspended":
            await release.wait()
            after_wait.append(True)

    monkeypatch.setattr(concurrency, "database_call", interrupt)
    request = asyncio.create_task(ModelClient().request("route", {}, Reply, account))
    try:
        done, _ = await asyncio.wait([request], timeout=2)
        assert done == {request}
    finally:
        release.set()
        await asyncio.gather(request, return_exceptions=True)
    assert request.cancelled() and len(calls) == 1 and not after_wait
    tokens = (20, 10) if status == 200 else (0, 0)
    assert commits == [sum(tokens)] and shared(provider) == (1, sum(tokens))
    assert settlements == ([] if callback == "unknown_sql" else [("admitted", *tokens)])


async def test_unmarked_callback_can_reject_arbitrary_introspection(provider, monkeypatch):  # noqa: F811
    calls = simulate(monkeypatch, reply())

    class Account:
        def __getattr__(self, key):
            raise TypeError("Only call this object")

        async def __call__(self, *args):
            return args[:2]

    assert (await ModelClient().request("verify", {}, Reply, Account())).status == "ok"
    assert len(calls) == 1


@pytest.mark.parametrize("local", [False, True])
async def test_inflight_stop_cannot_wait_forever_on_a_new_settlement(provider, monkeypatch, local):  # noqa: F811
    started, release = asyncio.Event(), asyncio.Event()
    charges, resumed = [], []

    class PausedWire(httpx.AsyncByteStream):
        async def __aiter__(self):
            started.set()
            await release.wait()
            yield b""

    async def account(prompt, completion, elapsed, reserve, receipt):
        charges.append((reserve, prompt, completion))
        if not reserve:
            await release.wait()
            resumed.append(True)
        return prompt, completion

    monkeypatch.setattr(model_accounting, "_CLEANUP_SECONDS", 0.03)
    calls = simulate(monkeypatch, httpx.Response(200, stream=PausedWire()), reply())
    client = ModelClient()
    callback = model_accounting.local_ledger(account) if local else account
    request = asyncio.create_task(client.request("route", {}, Reply, callback))
    try:
        await asyncio.wait_for(started.wait(), 3)
        request.cancel()
        done, _ = await asyncio.wait([request], timeout=0.6)
    finally:
        release.set()
        await asyncio.gather(request, return_exceptions=True)
    assert done == {request} and request.cancelled()
    assert len(calls) == 1 and not resumed
    tokens = client.usage_totals["estimated_input"], client.usage_totals["estimated_output"]
    assert charges == [(True, *tokens), (False, *tokens)] and shared(provider) == (1, sum(tokens))


async def test_cancellation_waiting_for_task_lock_cannot_admit_later(controlled, monkeypatch):  # noqa: F811
    runner, config = controlled
    entered = asyncio.Event()

    class ObservedLock(asyncio.Lock):
        async def acquire(self):
            if self.locked():
                entered.set()
            return await super().acquire()

    runner.classification_account_lock = ObservedLock()
    monkeypatch.setattr(model_accounting, "_CLEANUP_SECONDS", 0.03)
    calls = simulate(monkeypatch)
    async with runner.classification_account_lock:
        request = asyncio.create_task(runner.ask_model("verify", {}, Reply))
        await asyncio.wait_for(entered.wait(), 2)
        await cancel_twice(request)
        done, _ = await asyncio.wait([request], timeout=1)
    with pytest.raises(asyncio.CancelledError):
        await request
    assert done == {request} and not calls and shared(config) == (0, 0)
    with transaction() as session:
        assert session.get(AgentTask, runner.id).model_calls == 0


@pytest.mark.parametrize("managed", [True, False])
async def test_native_sql_can_drain_beyond_the_caller_cleanup_budget(monkeypatch, managed):
    entered, drained, deliver = asyncio.Event(), asyncio.Event(), threading.Event()
    execute = provider_quota.reserve
    close = concurrency.IOExecutor.close
    loop = asyncio.get_running_loop()
    commits = []

    def held(*args):
        receipt = execute(*args)
        commits.append(receipt)
        loop.call_soon_threadsafe(entered.set)
        assert deliver.wait(5)
        return receipt

    async def observe_close(pool):
        await close(pool)
        drained.set()

    monkeypatch.setattr(model_accounting, "_CLEANUP_SECONDS", 0.03)
    monkeypatch.setattr(provider_quota, "reserve", held)
    monkeypatch.setattr(concurrency.IOExecutor, "close", observe_close)
    executor = concurrency.IOExecutor(1) if managed else None
    binding = concurrency.active_io.set(executor)
    request = asyncio.create_task(model_accounting.reserve_shared("controlled", 23, 0, 0))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        await cancel_twice(request)
        done, _ = await asyncio.wait([request], timeout=0.7)
        assert not drained.is_set()
    finally:
        deliver.set()
        concurrency.active_io.reset(binding)
        if executor is not None:
            await executor.close()
        await asyncio.gather(request, return_exceptions=True)
        await asyncio.wait_for(drained.wait(), 3)
    assert done == {request} and request.cancelled() and len(commits) == 1
    from app.db import ProviderQuota

    with transaction() as session:
        row = session.get(ProviderQuota, "controlled")
        assert (row.requests, row.tokens) == (1, 23)


async def test_two_settlement_waiters_cannot_replay_or_change_the_first_receipt():
    calls = []
    started, resume = asyncio.Event(), asyncio.Event()

    async def quota(*args):
        calls.append(("shared", args[-1]))
        started.set()
        await resume.wait()

    async def account(*args):
        calls.append(("task", *args[:2]))

    admission = model_accounting.Admission(account, quota, object(), "anonymous", (1, 30), 20, 10, {}, 0,
                                          local=True)
    first = asyncio.create_task(admission.record(8, 4))
    await asyncio.wait_for(started.wait(), 1)
    await cancel_twice(first)
    await asyncio.gather(admission.reject(), admission.record(9, 5), admission.retain())
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await first
    assert calls == [("shared", 12), ("task", 8, 4)]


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
