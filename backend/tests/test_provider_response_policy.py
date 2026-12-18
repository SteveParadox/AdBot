"""Admitted response decisions through the actual ledger and an in-memory HTTP peer."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app import provider_quota
from app.agent.model import ModelAccountingError, ModelClient, ModelRefusal, ModelUnclearRejection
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
