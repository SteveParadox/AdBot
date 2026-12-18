"""Admitted response decisions through the actual ledger and an in-memory HTTP peer."""
import asyncio
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace

import httpx
import pytest

from app import concurrency, provider_quota
from app.agent.model import (
    ModelAccountingError, ModelClient, ModelDeadlineExceeded, ModelRefusal, ModelUnclearRejection,
)
from app.db import ProviderQuota, transaction
from test_provider_error_integrity import Ledger, peers  # noqa: F401
from test_provider_reliability import Reply, provider, reply, simulate  # noqa: F401


@pytest.fixture
def chain(peers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(provider_quota, "time", SimpleNamespace(time=lambda: 601.0))
    return peers


def usage(cfg, index=0):
    endpoint, key, _ = cfg.model_providers()[index]
    with transaction() as session:
        item = session.get(ProviderQuota, provider_quota.identity(endpoint, key.get_secret_value()))
        return (item.requests, item.tokens) if item else (0, 0)


@pytest.mark.parametrize(("status", "detail"), [
    (400, '{"message":{"refusal":"declined"}}'),
    (403, '{"error":{"message":{"refusal":"declined"}}}'),
    (413, '{"done_reason":"content_filter"}'),
    (429, '{"error":{"done_reason":"blocked"}}'),
    (503, '{"done_reason":"safety","eval_count":NaN}'),
    (422, '{"done_reason":"refusal","done_reason":"stop"}'),
    (451, '{"choices":[{"finish_reason":"refused"}]}'),
])
async def test_refusal_terminates_a_native_request(chain, monkeypatch, status, detail):
    monkeypatch.setattr(chain, "ai_provider_order", "local,openrouter")
    monkeypatch.setattr(chain, "ai_base_url", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(chain, "ai_ollama_native", True)
    calls = simulate(monkeypatch, httpx.Response(status, content=detail), reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    with pytest.raises(ModelRefusal):
        await model.request("verify", {}, Reply, ledger)
    assert len(calls) == 1 and "format" in calls[0]
    assert not events and not model.authentication_rejections and not model.request_text_limits
    assert ledger.charged == ledger.admitted and len(ledger.admitted) == 1
    assert usage(chain, 0) == (1, sum(ledger.admitted[0])) and usage(chain, 1) == (0, 0)


@pytest.mark.parametrize(("status", "generated", "refund"), [
    (201, False, False), (202, False, False), (206, False, False),
    (400, False, True), (408, False, False), (413, False, True),
    (413, True, False), (429, True, False), (503, False, False),
])
async def test_admission_tracks_generation_uncertainty(chain, monkeypatch, status, generated, refund):
    detail = {"failed_generation": "untrusted output"} if generated else {}
    calls = simulate(monkeypatch, httpx.Response(status, json={"error": detail}), reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    result = await model.request("route", {}, Reply, ledger)
    assert result.status == "ok" and len(calls) == len(ledger.admitted) == 2
    assert [call["model"] for call in calls] == [chain.ai_model, chain.openrouter_model]
    first = (0, 0) if refund else ledger.admitted[0]
    assert ledger.charged == [first, (20, 10)]
    assert usage(chain) == (1, sum(first)) and usage(chain, 1) == (1, 30)
    assert "untrusted output" not in json.dumps([calls, events])
    assert (model.usage_totals["estimated_input"], model.usage_totals["estimated_output"]) == first


@pytest.mark.parametrize("interrupt", [asyncio.CancelledError, TimeoutError])
@pytest.mark.parametrize("cause", ["invalid-fields", "missing-envelope", "oversize", "transport"])
async def test_event_interruption_cannot_lose_or_duplicate_a_receipt(chain, monkeypatch, cause, interrupt):
    async def interrupted(event):
        raise interrupt

    class LostBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"{"
            raise httpx.ReadError("untrusted")

    failure = {
        "invalid-fields": reply(content="{}"),
        "missing-envelope": httpx.Response(200, content=b"{"),
        "oversize": httpx.Response(200, content=b"x" * 2_000_001),
        "transport": httpx.Response(200, stream=LostBody()),
    }[cause]
    calls = simulate(monkeypatch, failure, reply())
    model, ledger = ModelClient(), Ledger()
    model.on_provider_event = interrupted
    expected = asyncio.CancelledError if interrupt is asyncio.CancelledError else ModelAccountingError
    with pytest.raises(expected):
        await model.request("verify", {}, Reply, ledger)
    assert len(calls) == len(ledger.admitted) == len(ledger.charged) == 1
    if cause == "invalid-fields":
        assert ledger.charged == [(20, 10)] and usage(chain) == (1, 30)
    else:
        ledger.confirm_estimate(chain, model)
    assert usage(chain, 1) == (0, 0)


@pytest.mark.parametrize("status", [200, 403, 500])
async def test_decoding_failure_cannot_validate_a_response_or_infer_an_outage(chain, monkeypatch, status):
    class BrokenBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"this is not compressed"

    broken = httpx.Response(status, headers={"content-encoding": "gzip"}, stream=BrokenBody())
    calls = simulate(monkeypatch, broken, reply())
    model, ledger = ModelClient(), Ledger()
    if status == 200:
        assert (await model.request("route", {}, Reply, ledger)).status == "ok"
        assert len(calls) == 2 and calls[1]["model"] == chain.openrouter_model
        assert ledger.charged == [ledger.admitted[0], (20, 10)]
    else:
        with pytest.raises(ModelUnclearRejection):
            await model.request("route", {}, Reply, ledger)
        assert len(calls) == 1
        ledger.confirm_estimate(chain, model)
    assert usage(chain) == (1, sum(ledger.admitted[0]))
    assert not model.authentication_rejections and not model.provider_cooldowns


@pytest.mark.parametrize("phase", ["header", "refund", "retain", "notice", "receipt"])
async def test_wire_deadline_cannot_interrupt_a_local_transaction(chain, monkeypatch, phase):
    """Force a real timeout at a deterministic yield if local work inherits the HTTP timer."""
    active, completed = [], []

    @asynccontextmanager
    async def watch(seconds):
        async with asyncio.timeout(seconds) as timer:
            active.append(timer)
            try:
                yield timer
            finally:
                active.pop()

    async def checkpoint(step):
        if step == phase and not completed:
            if active and active[-1].when() is not None:
                active[-1].reschedule(asyncio.get_running_loop().time())
                await asyncio.sleep(0)
            completed.append(step)

    actual = concurrency.database_call

    async def write(action, *args):
        if action == provider_quota.cooldown:
            await checkpoint("header")
        return await actual(action, *args)

    ledger, model = Ledger(), ModelClient()

    async def charge(prompt, completion, latency, reserve, receipt):
        if not reserve:
            await checkpoint("receipt" if prompt == 20 else "refund" if prompt == 0 else "retain")
        return ledger(prompt, completion, latency, reserve, receipt)

    async def notice(event):
        await checkpoint("notice")

    monkeypatch.setattr("app.agent.model.asyncio", SimpleNamespace(
        timeout=watch, sleep=asyncio.sleep, get_running_loop=asyncio.get_running_loop,
        CancelledError=asyncio.CancelledError,
    ))
    monkeypatch.setattr(concurrency, "database_call", write)
    model.on_provider_event = notice
    if phase in {"header", "receipt"}:
        initial = reply()
        if phase == "header":
            initial.headers.update({"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "10s"})
    else:
        reason = {"code": "json_validate_failed"} if phase == "retain" else {"message": "unsupported json_schema"}
        initial = httpx.Response(400, json={"error": reason})
    calls = simulate(monkeypatch, initial, reply())
    assert (await model.request("route", {}, Reply, charge)).status == "ok"
    assert completed == [phase]
    count = 1 if phase in {"header", "receipt"} else 2
    assert [r["model"] for r in calls] == [chain.ai_model] * count
    assert len(ledger.admitted) == len(ledger.charged) == count
    assert ledger.charged[-1] == (20, 10)
    assert usage(chain) == (count, sum(sum(row) for row in ledger.charged)) and usage(chain, 1) == (0, 0)


async def test_failed_reset_update_retains_the_unread_attempt(chain, monkeypatch):
    def failed(*args):
        raise TimeoutError

    monkeypatch.setattr(provider_quota, "cooldown", failed)
    calls = simulate(monkeypatch, httpx.Response(429), reply())
    model, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelAccountingError):
        await model.request("route", {}, Reply, ledger)
    assert len(calls) == 1
    ledger.confirm_estimate(chain, model)


async def test_slice_spent_writing_quota_does_not_trigger_fallback(chain, monkeypatch):
    @asynccontextmanager
    async def due_during_update(seconds):
        # The network timer is suspended at the start of the quota write.
        # By completion its former absolute deadline has already passed.
        async with asyncio.timeout(None) as timer:
            yield SimpleNamespace(when=asyncio.get_running_loop().time, reschedule=timer.reschedule)

    class ResponseBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            await asyncio.sleep(0)
            yield reply().content

    monkeypatch.setattr("app.agent.model.asyncio", SimpleNamespace(
        timeout=due_during_update, sleep=asyncio.sleep, get_running_loop=asyncio.get_running_loop,
        CancelledError=asyncio.CancelledError,
    ))
    headers = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "10s"}
    calls = simulate(monkeypatch, httpx.Response(200, headers=headers, stream=ResponseBody()), reply())
    model, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelDeadlineExceeded):
        await model.request("route", {}, Reply, ledger)
    assert len(calls) == 1 and not model.provider_cooldowns
    ledger.confirm_estimate(chain, model)


@pytest.mark.parametrize("status", [200, 400, 403, 503])
async def test_interrupted_transport_preserves_uncertainty(chain, monkeypatch, status):
    class Interrupted(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"error":'
            raise httpx.ReadTimeout("interrupted")

    model, ledger = ModelClient(), Ledger()
    calls = simulate(monkeypatch, httpx.Response(status, stream=Interrupted()), reply())
    if status == 200:
        assert (await model.request("route", {}, Reply, ledger)).status == "ok"
        assert len(calls) == 2 and ledger.charged == [ledger.admitted[0], (20, 10)]
    else:
        with pytest.raises(ModelUnclearRejection):
            await model.request("route", {}, Reply, ledger)
        assert len(calls) == 1 and not model.authentication_rejections
        ledger.confirm_estimate(chain, model)


async def test_unbounded_retry_after_cannot_outlive_the_provider_slice(chain, monkeypatch):
    waiting = []

    async def wait(seconds):
        waiting.append(seconds)

    monkeypatch.setattr(chain, "ai_provider_order", "")
    monkeypatch.setattr(chain, "ai_fallback_provider", "disabled")
    monkeypatch.setattr(chain, "ai_retries", 2)
    monkeypatch.setattr("app.agent.model.asyncio", SimpleNamespace(
        timeout=asyncio.timeout, sleep=wait, CancelledError=asyncio.CancelledError,
    ))
    calls = simulate(monkeypatch, httpx.Response(503, headers={"retry-after": "100000"}), reply())
    model, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelDeadlineExceeded):
        await model.request("route", {}, Reply, ledger)
    assert len(calls) == 1 and not waiting
    ledger.confirm_estimate(chain, model)


@pytest.mark.parametrize("detail", [
    '{"usage":{"prompt_tokens":30}}',
    '{"usage":{"completion_tokens":2}}',
    '{"usage":{"total_tokens":27}}',
    '{"usage":{"completion_tokens":2,"completion_tokens":0}}',
    '{"error":{"usage":{"total_tokens":1e999}}}',
    '{"eval_count":3,"prompt_eval_count":7}',
    '{"choices":[{"message":{"content":"untrusted output"}}]}',
])
async def test_error_with_usage_or_output_cannot_refund_the_attempt(chain, monkeypatch, detail):
    calls = simulate(monkeypatch, httpx.Response(422, content=detail), reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    assert (await model.request("verify", {}, Reply, ledger)).status == "ok"
    assert len(calls) == len(ledger.admitted) == 2 and calls[-1]["model"] == chain.openrouter_model
    assert ledger.charged == [ledger.admitted[0], (20, 10)]
    assert usage(chain) == (1, sum(ledger.admitted[0]))
    assert events[0]["failure_category"] == "response_contract"
    assert "untrusted output" not in json.dumps([calls, events])


@pytest.mark.parametrize(("status", "category"), [
    (200, "response_contract"), (202, "response_contract"), (401, "credentials"),
    (408, "timeout"), (413, "response_contract"), (429, "rate_limit"), (503, "provider_outage"),
])
async def test_wire_outcome_determines_the_safe_diagnostic(chain, monkeypatch, status, category):
    if status == 200:
        failure = reply(usage={"prompt_tokens": "invalid"})
    elif status == 413:
        failure = httpx.Response(status, json={"failed_generation": "untrusted output"})
    else:
        failure = httpx.Response(status)
    calls = simulate(monkeypatch, failure, reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    assert (await model.request("verify", {}, Reply, ledger)).status == "ok"
    assert len(calls) == 2 and len(events) == 1
    assert events[0]["failure_category"] == category
    assert "untrusted output" not in json.dumps([calls, events])
