"""Quota receipts and zero-token settlements at real async accounting boundaries."""
import asyncio
from collections import Counter
import threading

import httpx
import pytest

from app import provider_quota
from app.agent.model import ModelClient
from app.concurrency import IOExecutor, active_io
from app.db import ProviderQuota, transaction
from test_provider_reliability import provider, reply, simulate, Reply  # noqa: F401
from test_research_recovery import engine


@pytest.mark.parametrize("repeat_cancel", [False, True])
async def test_cancel_waiting_for_an_admission_receipt_refunds_only_its_own_quota(provider, monkeypatch, repeat_cancel):  # noqa: F811
    monkeypatch.setattr(provider, "ai_provider_rpm", 2)
    key = provider_quota.identity(provider.groq_base_url, provider.groq_api_key.get_secret_value())
    provider_quota.reserve(key, 99, 2, 0)
    original = provider_quota.reserve
    committed, deliver = asyncio.Event(), threading.Event()
    loop = asyncio.get_running_loop()

    def delayed_reserve(*args):
        receipt = original(*args)
        loop.call_soon_threadsafe(committed.set)
        assert deliver.wait(5)
        return receipt

    calls = simulate(monkeypatch, reply())
    task_admissions = []
    async with IOExecutor(1) as io:
        token = active_io.set(io)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(provider_quota, "reserve", delayed_reserve)
                request = asyncio.create_task(ModelClient().request(
                    "route", {}, Reply, lambda *args: task_admissions.append(args),
                ))
                try:
                    await asyncio.wait_for(committed.wait(), 3)
                    request.cancel()
                    if repeat_cancel:
                        await asyncio.sleep(0)
                        request.cancel()
                finally:
                    deliver.set()
                with pytest.raises(asyncio.CancelledError):
                    await request
            assert not calls and not task_admissions
        finally:
            active_io.reset(token)
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert (row.requests, row.tokens) == (1, 99)
    await ModelClient().request("route", {}, Reply, lambda *_: (0, 0))
    assert len(calls) == 1


@pytest.mark.parametrize("status", [400, 422])
async def test_rejected_prompt_refunds_research_capacity_before_correction(provider, monkeypatch, status):  # noqa: F811
    durable = Counter()
    async def charge(**delta):
        durable.update(delta)
    research = engine(charge=charge)
    research.model = ModelClient()
    research.budget = research.budget.model_copy(update={"calls": 2, "tokens": 1550})
    monkeypatch.setattr(provider, "ai_max_output_tokens", 640)
    calls = simulate(monkeypatch, httpx.Response(status, json={
        "error": {"message": "unsupported response_format json_schema"},
    }), reply())
    result = await research.ask("research_direct", "Answer concisely.", Reply, {"objective": "Read the date."})
    assert result is not None and result.status == "ok" and len(calls) == 2
    assert durable == {"model_calls": 2, "tokens_charged": 30}
    assert research.token_count == engine(usage=durable).token_count == 30
    assert research.metrics["prompt_tokens"] + research.metrics["completion_tokens"] == 30


async def test_explicit_zero_settles_but_unknown_cost_keeps_the_estimate():
    durable = Counter(model_calls=3, tokens_charged=500)
    async def charge(**delta):
        durable.update(delta)
    research = engine(usage=durable, charge=charge)
    admitted = await research.account(100, 50, 0, True, {})
    await research.account(0, 0, 5, False, admitted)
    assert durable == {"model_calls": 4, "tokens_charged": 500}
    admitted = await research.account(320, 400, 0, True, {})
    await research.account(320, 400, 7, False, admitted)
    assert durable == {"model_calls": 5, "tokens_charged": 1220}
    assert research.token_count == 1220
