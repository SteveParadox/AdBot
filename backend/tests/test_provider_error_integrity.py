"""Failure metadata and adverse receipts using only synthetic transports."""
import json

import httpx
import pytest

from app.agent.model import ModelClient, ModelError, ModelRefusal
from app.db import ProviderQuota, transaction
from app.provider_quota import identity
from test_provider_reliability import Reply, provider, reply, simulate  # noqa: F401


@pytest.fixture
def peers(provider, monkeypatch):  # noqa: F811
    monkeypatch.setattr(provider, "ai_provider_order", "groq,openrouter")
    monkeypatch.setattr(provider, "openrouter_base_url", "https://second.test/v1")
    monkeypatch.setattr(provider, "openrouter_model", "second-fixture")
    return provider


class Ledger:
    def __init__(self):
        self.admitted = []
        self.charged = []

    def __call__(self, prompt, completion, latency, reserve, previous):
        if reserve:
            self.admitted.append((prompt, completion))
            return prompt, completion
        self.charged.append((prompt, completion))

    def confirm_estimate(self, cfg, model):
        assert self.charged == self.admitted and len(self.admitted) == 1
        assert self.charged[0] == (model.usage_totals["estimated_input"], model.usage_totals["estimated_output"])
        assert model.usage_totals["reported_input"] == model.usage_totals["reported_output"] == 0
        key = identity(cfg.groq_base_url, cfg.groq_api_key.get_secret_value())
        with transaction() as session:
            row = session.get(ProviderQuota, key)
            assert row.requests == 1 and row.tokens == sum(self.charged[0])


@pytest.mark.parametrize("counter", ["NaN", "1e400", "-Infinity", "9" * 5000], ids=("nan", "overflow", "inf", "bigint"))
@pytest.mark.parametrize("signal", [
    {"finish_reason": "content_filter"},
    {"message": {"refusal": "untrusted diagnostic"}},
])
async def test_invalid_counter_cannot_erase_a_refusal(peers, counter, signal, monkeypatch):
    body = json.dumps({"choices": [signal], "usage": {"completion_tokens": "replace"}}).replace('"replace"', counter)
    calls = simulate(monkeypatch, httpx.Response(200, content=body), reply())
    client, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelRefusal) as error:
        await client.request("route", {}, Reply, ledger)
    assert "untrusted diagnostic" not in str(error.value) and len(calls) == 1
    ledger.confirm_estimate(peers, client)


@pytest.mark.parametrize("status", [400, 403, 422, 451])
async def test_long_error_code_after_large_body_is_still_terminal(peers, status, monkeypatch):
    body = {"error": {"message": "unsupported response_format " * 650, "code": "content_policy_violation"}}
    calls = simulate(monkeypatch, httpx.Response(status, json=body), reply())
    client, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelRefusal):
        await client.request("verify", {}, Reply, ledger)
    assert len(calls) == 1 and not client.authentication_rejections
    ledger.confirm_estimate(peers, client)


@pytest.mark.parametrize("code", ["json_validate_failed", "tool_use_failed"])
async def test_failed_generation_beyond_short_diagnostic_retains_usage_and_is_not_cached(peers, code, monkeypatch):
    detail = "unsupported response_format " * 500
    body = {"error": {"failed_generation": detail, "code": code}}
    calls = simulate(monkeypatch, httpx.Response(400, json=body), reply(), reply())
    ledger = Ledger()
    assert (await ModelClient().request("route", {}, Reply, ledger)).status == "ok"
    assert (await ModelClient().request("route", {}, Reply, ledger)).status == "ok"
    assert ledger.charged == [ledger.admitted[0], (20, 10), (20, 10)]
    assert calls[1]["model"] == (peers.ai_model if code == "json_validate_failed" else "second-fixture")
    if code == "json_validate_failed":
        assert calls[1]["response_format"]["type"] == "json_object"
        assert "schema" in json.loads(calls[1]["messages"][1]["content"])
    assert calls[2]["response_format"]["type"] == "json_schema"
    assert all("unsupported response_format" not in json.dumps(row) for row in calls)


async def test_over_budget_rejection_is_ambiguous_and_never_replayed(peers, monkeypatch):
    body = {"error": {"message": "x" * 2_000_100, "code": "content_filter"}}
    calls = simulate(monkeypatch, httpx.Response(400, json=body), reply())
    client, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelError):
        await client.request("verify", {}, Reply, ledger)
    assert len(calls) == 1
    ledger.confirm_estimate(peers, client)


async def test_nonfinite_value_without_refusal_must_not_validate(peers, monkeypatch):
    payload = reply().json()
    raw = json.dumps({**payload, "other": "replace"}).replace('"replace"', "1e500")
    calls = simulate(monkeypatch, httpx.Response(200, content=raw), reply(content='{"status":"second"}'))
    assert (await ModelClient().request("route", {}, Reply, Ledger())).status == "second"
    assert len(calls) == 2


@pytest.mark.parametrize("body", [
    b'{"choices":[{"finish_reason":"safety"}],"usage":{"prompt_tokens":1,"prompt_tokens":2}}',
    b'{"choices":[{"finish_reason":"safety"}],"choices":[]}',
    b'{"choices":[],"choices":[{"message":{"refusal":"declined"}}]}',
    b'{"error":{"refusal":"declined"}}',
    b'{"error":{"status":"blocked"}}',
])
async def test_repeated_metadata_cannot_mask_a_refusal(peers, monkeypatch, body):
    calls = simulate(monkeypatch, httpx.Response(200, content=body), reply())
    client, ledger = ModelClient(), Ledger()
    with pytest.raises(ModelRefusal):
        await client.request("verify", {}, Reply, ledger)
    assert len(calls) == 1
    ledger.confirm_estimate(peers, client)


async def test_failed_generation_with_bad_usage_keeps_estimate_without_learning_a_feature(peers, monkeypatch):
    body = (b'{"error":{"code":"json_validate_failed","failed_generation":"unsupported response_format"},'
            b'"usage":{"prompt_tokens":NaN}}')
    calls = simulate(monkeypatch, httpx.Response(400, content=body), reply(), reply())
    ledger = Ledger()
    for _ in range(2):
        await ModelClient().request("route", {}, Reply, ledger)
    assert ledger.charged[0] == ledger.admitted[0]
    assert calls[-1]["response_format"]["type"] == "json_schema"
    assert all("unsupported response_format" not in json.dumps(request) for request in calls)
