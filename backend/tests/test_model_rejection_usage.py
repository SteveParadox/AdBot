"""An error may carry evidence that a compatible endpoint already spent tokens."""
import json

import httpx
import pytest

from app.agent.model import ModelClient
from test_provider_error_integrity import Ledger, peers  # noqa: F401
from test_provider_reliability import Reply, provider, reply, simulate  # noqa: F401


@pytest.mark.parametrize("receipts", [
    {"usage": {"input_tokens": 43, "output_tokens": 4}},
    {"usage": {"output_tokens": 1}},
    {"usage": {"completion_tokens_details": {"reasoning_tokens": 5}}},
    {"usage": {"prompt_tokens_details": {"cached_tokens": 34}}},
    {"usage": {"output_tokens_details": {"audio_tokens": 12}}},
    {"usage": {"input_tokens": 0, "output_tokens_details": {"reasoning_tokens": "6"}}},
    {"usage": {"total_tokens": 0, "novel_counters": {"units": 5}}},
    {"usageMetadata": {"promptTokenCount": 17}},
    {"input_tokens": 7},
    {"output_tokens": 3},
    {"response": "unrendered native response"},
    {"response": {"output": ["generated"]}},
])
async def test_unexpected_charge_signal_blocks_refund_and_capability_learning(peers, monkeypatch, receipts):  # noqa: F811
    body = {"error": {"message": "response_format is not supported"}, **receipts}
    calls = simulate(monkeypatch, httpx.Response(422, json=body), reply(), reply())
    ledger = Ledger()
    for purpose in ("route", "verify"):
        assert (await ModelClient().request(purpose, {}, Reply, ledger)).status == "ok"
    assert ledger.charged == [ledger.admitted[0], (20, 10), (20, 10)]
    assert [request["model"] for request in calls] == [peers.ai_model, peers.openrouter_model, peers.ai_model]
    assert calls[0]["response_format"]["type"] == calls[2]["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("message", [
    {"tool_calls": [{"function": {"name": "never-dispatch", "arguments": {}}}]},
    {"function_call": {"name": "never-dispatch"}},
    {"thinking": "never-dispatch"},
    {"reasoning_content": "never-dispatch"},
])
async def test_nontext_native_generation_cannot_be_refunded_or_replayed(peers, monkeypatch, message):  # noqa: F811
    monkeypatch.setattr(peers, "ai_provider_order", "local,openrouter")
    monkeypatch.setattr(peers, "ai_base_url", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(peers, "ai_ollama_native", True)
    failure = httpx.Response(400, json={"message": {"content": "", **message}})
    calls = simulate(monkeypatch, failure, reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    assert (await model.request("route", {}, Reply, ledger)).status == "ok"
    assert ledger.charged == [ledger.admitted[0], (20, 10)]
    assert len(calls) == 2 and calls[1]["model"] == peers.openrouter_model
    assert "never-dispatch" not in json.dumps([events, calls])


@pytest.mark.parametrize("receipt", [
    {}, {"usage": {}}, {"usage": None}, {"response": ""},
    {"usage": {"input_tokens": 0, "output_tokens": 0, "output_tokens_details": {"reasoning_tokens": 0}}},
])
async def test_definite_feature_rejections_still_release_tokens(peers, monkeypatch, receipt):  # noqa: F811
    body = {"error": {"message": "response_format is not supported"}, **receipt}
    calls = simulate(monkeypatch, httpx.Response(422, json=body), reply())
    ledger = Ledger()
    assert (await ModelClient().request("route", {}, Reply, ledger)).status == "ok"
    assert ledger.charged == [(0, 0), (20, 10)]
    assert [request["model"] for request in calls] == [peers.ai_model, peers.ai_model]
    assert [request["response_format"]["type"] for request in calls] == ["json_schema", "json_object"]
