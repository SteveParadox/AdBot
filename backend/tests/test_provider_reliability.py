"""Transport-only provider regressions. All endpoints use MockTransport."""
import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel, SecretStr

from app.agent import capability_registry
from app.agent.contracts import Decision
from app.agent.model import ModelClient, ModelError
from app.config import settings
from app.db import ProviderQuota, transaction
from app.provider_quota import identity


class Reply(BaseModel):
    status: str


@pytest.fixture
def provider(monkeypatch):
    cfg = settings()
    monkeypatch.setattr(capability_registry, "registry", capability_registry.CapabilityRegistry())
    for name, value in {
        "ai_provider": "groq", "ai_model": "openai/gpt-oss-fixture", "ai_provider_order": "groq",
        "groq_base_url": "https://primary.test/v1", "groq_api_key": SecretStr("fixture"),
        "ai_retries": 0, "ai_provider_rpm": 0, "ai_provider_tpm": 0,
    }.items():
        monkeypatch.setattr(cfg, name, value)
    return cfg


def simulate(monkeypatch, *responses):
    requests = []
    original = httpx.AsyncClient

    def respond(request):
        requests.append(json.loads(request.content))
        return responses[len(requests) - 1]

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    return requests


def reply(*, usage=None, content='{"status":"ok"}', **choice):
    return httpx.Response(200, json={
        "choices": [{"message": {"content": content}, **choice}],
        "usage": usage if usage is not None else {"prompt_tokens": 20, "completion_tokens": 10},
    })


@pytest.mark.parametrize("response", [
    reply(finish_reason="content_filter"),
    reply(finish_reason="tool_calls"),
    reply(message={"refusal": "cannot comply", "content": '{"status":"ok"}'}),
    httpx.Response(200, content=b'{"choices":[],"choices":[{"message":{"content":"{\\"status\\":\\"ok\\"}"}}]}'),
    reply(usage={"prompt_tokens": 10**40, "completion_tokens": 4}),
])
async def test_reject_unfinished_or_ambiguous(provider, monkeypatch, response):
    simulate(monkeypatch, response)
    client = ModelClient()
    with pytest.raises(ModelError):
        await client.request("verify", {}, Reply, lambda *args: (1, 1))
    assert client.models_used == set()


async def test_retry_rejection_keeps_rpm(provider, monkeypatch):
    monkeypatch.setattr("app.provider_quota.time", SimpleNamespace(time=lambda: 1000))
    requests = simulate(monkeypatch, httpx.Response(413), reply())
    await ModelClient().request("decide", {"current_page": {"text": "article " * 1200}}, Reply, lambda *args: (1, 1))
    key = identity(provider.groq_base_url, provider.groq_api_key.get_secret_value())
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert row.requests == len(requests) == 2
        assert row.tokens == 30


async def test_declared_unsupported_422_retries_without_schema(provider, monkeypatch):
    requests = simulate(monkeypatch, httpx.Response(422, text="Unsupported response_format json_schema"), reply())
    assert (await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))).status == "ok"
    assert [body["response_format"]["type"] for body in requests] == ["json_schema", "json_object"]
    assert "schema" in json.loads(requests[1]["messages"][1]["content"])


async def test_mixed_usage_reporting(provider, monkeypatch):
    simulate(monkeypatch, reply(usage={"prompt_tokens": 16}))
    model = ModelClient()
    await model.request("verify", {}, Reply, lambda *args: (1, 1))
    assert model.usage_totals["reported_input"] == 16
    assert model.usage_totals["estimated_output"] == provider.ai_max_output_tokens


async def test_schema_in_wire_format_has_room_for_objective(provider, monkeypatch):
    monkeypatch.setattr(provider, "ai_max_request_chars", 4000)
    content = json.dumps({"decision": "OBSERVE", "observation": "Unclear", "reason": "Inspect",
                          "confidence": 0.9, "expected_result": "More data"})
    requests = simulate(monkeypatch, reply(content=content))
    payload = {"objective": "Find the release notes", "form_input_enabled": False,
               "execution_route": {"name": "informational"}}
    await ModelClient().request("decide", payload, Decision, lambda *args: (1, 1))
    assert requests[0]["response_format"]["type"] == "json_schema"
    assert json.loads(requests[0]["messages"][1]["content"])["objective"] == payload["objective"]


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize("chain", ["", "groq"])
async def test_auth_rejection_is_not_a_contract_outage(provider, monkeypatch, status, chain):
    from app.agent.model import ModelProvidersUnavailable

    provider.ai_provider_order = chain
    requests = simulate(monkeypatch, httpx.Response(status), reply())
    client = ModelClient()
    for _ in range(2):
        with pytest.raises(ModelError, match=f"HTTP {status}") as caught:
            await client.request("verify", {}, Reply, lambda *args: (1, 1))
        if chain:
            assert isinstance(caught.value, ModelProvidersUnavailable)
            assert caught.value.retry_after is None
            assert caught.value.failures[0]["failure_category"] == "credentials"
    assert len(requests) == 1
    # A new task must be able to try the same schema after access is restored.
    result = await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))
    assert result.status == "ok"
    assert len(requests) == 2


@pytest.mark.parametrize("detail", [
    "missing properties: 'tab_id'",
    "input_method expected string but got null",
    "unsupported response_format in untrusted generated text",
])
async def test_groq_generation_errors_do_not_downgrade_next_decision(provider, monkeypatch, detail):
    failure = httpx.Response(400, json={"error": {
        "code": "json_validate_failed", "message": "Generated JSON does not match the expected schema",
        "failed_generation": detail,
    }})
    valid = reply(content=json.dumps({
        "decision": "SET_CHECKED", "checked": True, "target": {"element_id": "b"},
        "observation": "Remote only is unchecked", "reason": "Enable remote",
        "expected_result": "Checked", "confidence": 1,
    }))
    requests = simulate(monkeypatch, failure, valid, valid)
    client = ModelClient()
    for _ in range(2):
        result = await client.request("decide", {"objective": "Enable remote only."}, Decision, lambda *args: (1, 1))
        assert result.checked and result.target.element_id == "b"
    assert [body["response_format"]["type"] for body in requests] == ["json_schema", "json_object", "json_schema"]
    assert all(detail not in json.dumps(body) for body in requests)


@pytest.mark.parametrize("chain", ["", "groq"])
@pytest.mark.parametrize("failure", [
    httpx.Response(400, json={"error": {"code": "tool_use_failed",
                                       "failed_generation": "unsupported json_schema maximum input tokens"}}),
    httpx.Response(400, json={"error": {"message": "Invalid request"}}),
    reply(content="{}"),
    reply(content="wrong shape"),
    reply(finish_reason="length"),
    reply(usage={"prompt_tokens": "12", "completion_tokens": 1}),
    httpx.Response(200, content=b"x" * 2_000_001),
])
async def test_single_provider_bad_answer_does_not_disable_unrelated_tasks(provider, monkeypatch, chain, failure):
    provider.ai_provider_order = chain
    requests = simulate(monkeypatch, failure, reply())
    with pytest.raises(ModelError):
        await ModelClient().request("verify", {"objective": "First"}, Reply, lambda *args: (1, 1))
    assert len(requests) == 1
    result = await ModelClient().request("verify", {"objective": "Other"}, Reply, lambda *args: (1, 1))
    assert result.status == "ok" and len(requests) == 2
    assert requests[-1]["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("chain", ["", "groq"])
async def test_oversized_answer_preserves_provider_reset_and_usage_reservation(provider, monkeypatch, chain):
    provider.ai_provider_order = chain
    monkeypatch.setattr("app.provider_quota.time", SimpleNamespace(time=lambda: 1000))
    response = httpx.Response(200, content=b"x" * 2_000_001, headers={
        "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1m2s",
    })
    requests = simulate(monkeypatch, response, reply())
    client = ModelClient()
    with pytest.raises(ModelError, match="size limit"):
        await client.request("verify", {}, Reply, lambda *args: (1, 1))
    key = identity(provider.groq_base_url, provider.groq_api_key.get_secret_value())
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert row.cooldown_until == 1062
        assert row.tokens == client.usage_totals["estimated_input"] + client.usage_totals["estimated_output"] > 0
    with pytest.raises(ModelError, match="shared quota"):
        await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))
    assert len(requests) == 1


async def test_exhausted_generation_negotiation_does_not_poison_next_task(provider, monkeypatch):
    provider.ai_provider_order = ""
    failure = httpx.Response(400, json={"error": {"code": "json_validate_failed"}})
    requests = simulate(monkeypatch, failure, httpx.Response(400), reply())
    with pytest.raises(ModelError, match="HTTP 400"):
        await ModelClient().request("decide", {"objective": "First"}, Reply, lambda *args: (1, 1))
    result = await ModelClient().request("decide", {"objective": "Other"}, Reply, lambda *args: (1, 1))
    assert result.status == "ok"
    assert [r["response_format"]["type"] for r in requests] == ["json_schema", "json_object", "json_schema"]
