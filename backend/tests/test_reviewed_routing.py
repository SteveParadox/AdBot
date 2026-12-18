"""Synthetic reviews test the admission policy, never model quality."""
import json
import time

import httpx
import pytest
from pydantic import ValidationError

from app.agent.model import ModelBudgetExceeded, ModelClient, ModelProvidersUnavailable, ModelRefusal
from app.agent.model_context import request_system
from app.agent.provider_routing import RoutingReview, reviewed_order, routing_signature
from app.agent.runner import AgentRunner
from app.config import Settings
from app.db import AgentTask, transaction
from app.jobs import claim
from test_agent import new_task
from test_cloud_failover import cloud, Reply, success  # noqa: F401


@pytest.fixture
def chain(cloud, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cloud, "ai_provider_order", "groq,openrouter")
    monkeypatch.setattr(cloud, "ai_routing_reviews", ())
    return cloud


def example(cfg, *, visual=False, **overrides):
    signature = routing_signature(cfg, "verify", Reply, request_system("verify", {}), visual=visual)
    return {
        "version": 1, "approved": True, "revision": 7, "expires_at": int(time.time()) + 3600,
        "mode": "fixture", "purpose": "verify", "complexity": "simple",
        "report_sha256": "a" * 64, "dataset_sha256": "b" * 64,
        "configuration_sha256": signature, "samples": 25,
        "scores": [
            {"provider": "groq", "verified": 22, "false_successes": 0, "p95_ms": 200, "mean_cost_microusd": 30},
            {"provider": "openrouter", "verified": 22, "false_successes": 0, "p95_ms": 100, "mean_cost_microusd": 20},
        ], **overrides,
    }


def choose(cfg, *, visual=False):
    return reviewed_order(cfg, [0, 1], "verify", {}, Reply, request_system("verify", {}),
                          visual=visual, available_ms=1000)


def transport(monkeypatch, *responses):
    original, calls = httpx.AsyncClient, []

    def respond(request):
        calls.append(request.url.host)
        return responses[len(calls) - 1]

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    return calls


@pytest.mark.parametrize("change", [
    {"samples": 1}, {"samples": True}, {"approved": "true"}, {"report_sha256": ""}, {"reviewer_code": "run"},
    {"version": 2}, {"scores": []}, {"samples": 20},
])
def test_review_configuration_rejected(chain, change):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**chain.model_dump(), "ai_routing_reviews": [example(chain, **change)]})


@pytest.mark.parametrize("change", [
    {"mode": "live"}, {"configuration_sha256": "0" * 64}, {"approved": False},
    {"expires_at": 1}, {"purpose": "plan"}, {"complexity": "complex"},
])
def test_inapplicable_reviews_retain_primary(chain, change):
    chain.ai_routing_reviews = (RoutingReview(**example(chain, **change)),)
    assert choose(chain) == ([0, 1], None)


@pytest.mark.parametrize("candidate", [
    {"false_successes": 1}, {"verified": 21}, {"p95_ms": 205},
    {"mean_cost_microusd": None}, {"mean_cost_microusd": 31}, {"p95_ms": 1500, "verified": 25},
    {"mean_cost_microusd": 30, "p95_ms": 200},
])
def test_reject_regression_unknown_cost_or_unmeasured_gain(chain, candidate):
    review = example(chain)
    review["scores"][1].update(candidate)
    chain.ai_routing_reviews = (RoutingReview(**review),)
    assert choose(chain) == ([0, 1], None)


def test_complex_quality_gain_bound_to_deployment_and_no_implicit_activation(chain, monkeypatch):
    review = example(chain, complexity="complex")
    review["scores"][1].update(verified=24, p95_ms=400, mean_cost_microusd=60)
    cfg = Settings(_env_file=None, **{**chain.model_dump(), "ai_routing_reviews": [review]})
    assert choose(cfg) == ([0, 1], None)
    payload = {"success_criteria": ["feature A", "feature B"]}

    def order():
        return reviewed_order(cfg, [0, 1], "verify", payload, Reply, request_system("verify", payload),
                              visual=False, available_ms=1000)[0]

    assert order() == [1, 0]
    original = cfg.openrouter_model
    for field, value in [("openrouter_model", "different"), ("ai_max_output_tokens", 700),
                         ("openrouter_base_url", "https://other.test/v1"), ("ai_provider_order", "groq,local")]:
        with monkeypatch.context() as patch:
            patch.setattr(cfg, field, value)
            assert order() == [0, 1]
    assert cfg.openrouter_model == original
    cfg.ai_routing_reviews = cfg.ai_routing_reviews * 2
    assert order() == [0, 1]


def test_never_promote_text_model_for_image_or_cross_local_boundary(chain, monkeypatch):
    chain.ai_routing_reviews = (RoutingReview(**example(chain, visual=True)),)
    assert choose(chain, visual=True) == ([0, 1], None)
    monkeypatch.setattr(chain, "ai_provider_order", "groq,local")
    review = example(chain)
    review["scores"][1]["provider"] = "local"
    chain.ai_routing_reviews = (RoutingReview(**review),)
    assert choose(chain) == ([0, 1], None)


async def test_reviewed_primary_keeps_task_reserves_and_cannot_take_over_unrelated_calls(client, target, chain, monkeypatch):
    chain.ai_routing_reviews = (RoutingReview(**example(chain)),)
    task = new_task(client, target)
    runner = AgentRunner(*claim())
    calls = transport(monkeypatch, success(), success())
    await runner.ask_model("verify", {}, Reply)
    await runner.ask_model("route", {}, Reply)
    assert calls == ["openrouter.test", "groq.test"]
    assert not runner.model.fallback_active and not getattr(runner, "fallback_notified", 0)
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        requests = saved.memory["model_requests"]
        assert saved.model_calls == 2 and saved.prompt_tokens + saved.completion_tokens == 30
        assert requests[0]["routing"]["source"] == "evaluated"
        assert requests[0]["routing"]["revision"] == 7 and requests[0]["routing"]["mode"] == "fixture"
        assert "routing" not in requests[1]
        assert "https" not in json.dumps(requests) and "router-key" not in json.dumps(requests)
    with pytest.raises(ModelBudgetExceeded):
        runner.account(runner.options["max_tokens"] - 31, 1, 0, True, {
            "provider_index": 1, "primary_attempt": True, "routing": {"source": "evaluated"}})


async def test_selection_preserves_attempt_caps_and_respects_cooldowns(chain, monkeypatch):
    chain.ai_routing_reviews = (RoutingReview(**example(chain)),)
    calls = transport(monkeypatch, httpx.Response(503), success())
    model = ModelClient()
    model.provider_attempt_limit = 1
    with pytest.raises(ModelProvidersUnavailable, match="attempt budget"):
        await model.request("verify", {}, Reply, lambda *args: (1, 1))
    assert calls == ["openrouter.test"]
    assert (await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))).status == "ok"
    assert calls == ["openrouter.test", "groq.test"]


async def test_explicit_refusal_prevents_failover_even_if_json_is_present(chain, monkeypatch):
    response = httpx.Response(200, json={
        "choices": [{"message": {"content": '{"status":"ok"}', "refusal": "private diagnostic"}}],
        "usage": {"prompt_tokens": 31, "completion_tokens": 5},
    })
    calls = transport(monkeypatch, response)
    model = ModelClient()
    with pytest.raises(ModelRefusal) as refusal:
        await model.request("verify", {}, Reply, lambda *args: (1, 1))
    assert calls == ["groq.test"] and "private diagnostic" not in str(refusal.value)
    assert model.usage_totals["reported_input"] == 31 and model.usage_totals["reported_output"] == 5


async def test_context_uses_tighter_model_limit_and_exact_custom_verifier_prompt(chain, monkeypatch):
    monkeypatch.setattr(chain, "ai_context_windows", {"groq": 4000, chain.ai_model: 256})
    calls = transport(monkeypatch, success())
    await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))
    assert calls == ["openrouter.test"]
    assert request_system("verify", {}, "Check exact quotes.") == "Check exact quotes."


@pytest.mark.parametrize("bad", [
    {"endpoint": "https://other.test"}, {"max_output_tokens": True}, {"response": "script"},
    {"tools": ["write"]}, {"output": "unrecognized"}, {"reasoning": "run"},
])
def test_wire_profiles_cannot_configure_permissions_or_arbitrary_fields(chain, bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**chain.model_dump(), "ai_wire_profiles": {"groq:primary": bad}})


@pytest.mark.parametrize("response,reasoning,limit", [
    ("schema", "reasoning", 320), ("object", "reasoning_effort", 480), ("prompt", "off", 4096),
])
async def test_exact_profile_drives_wire_and_reservation_without_expanding_limits(chain, monkeypatch, response, reasoning, limit):
    from app.agent.capabilities import WireProfile
    monkeypatch.setattr(chain, "ai_wire_profiles", {"groq:primary": WireProfile(
        response=response, output="max_completion_tokens", reasoning=reasoning, max_output_tokens=limit,
    )})
    original, bodies, reservations = httpx.AsyncClient, [], []

    def respond(request):
        bodies.append(json.loads(request.content))
        return success()

    def account(prompt, completion, latency, reserve, receipt):
        if reserve:
            reservations.append(completion)
        return (prompt, completion)

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    await ModelClient().request("verify", {}, Reply, account)
    body, = bodies
    assert body["max_completion_tokens"] == reservations[0] == min(chain.ai_max_output_tokens, limit)
    assert "max_tokens" not in body
    assert ("schema" in json.loads(body["messages"][1]["content"])) == (response != "schema")
    assert body.get("response_format", {}).get("type") == {
        "schema": "json_schema", "object": "json_object", "prompt": None,
    }[response]
    assert ("reasoning" in body) == (reasoning == "reasoning")
    assert ("reasoning_effort" in body) == (reasoning == "reasoning_effort")


async def test_rejection_applies_to_identical_wire_profile_across_clients_only(chain, monkeypatch):
    from app.agent import capability_registry
    from app.agent.capabilities import WireProfile

    monkeypatch.setattr(capability_registry, "registry", capability_registry.CapabilityRegistry())
    bodies = []
    original = httpx.AsyncClient

    def respond(request):
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        return success()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    for reasoning in ("off", "off", "reasoning_effort", "off"):
        monkeypatch.setattr(chain, "ai_wire_profiles", {
            "groq:primary": WireProfile(response="object", reasoning=reasoning),
        })
        await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))
    assert [body.get("response_format", {}).get("type") for body in bodies] == [
        "json_object", None, None, "json_object", None,
    ]


async def test_per_deployment_ceiling_also_applies_to_truncated_retries(chain, monkeypatch):
    from app.agent.capabilities import WireProfile
    monkeypatch.setattr(chain, "ai_wire_profiles", {"groq:primary": WireProfile(max_output_tokens=1000)})
    monkeypatch.setattr(chain, "ai_max_output_tokens", 4096)
    calls = transport(monkeypatch, httpx.Response(200, json={"choices": [{"finish_reason": "length"}]}), success())
    assert (await ModelClient().request("decide", {}, Reply, lambda *args: (1, 1))).status == "ok"
    assert calls == ["groq.test", "openrouter.test"]


@pytest.mark.parametrize("reject_admission", [False, True])
async def test_accounting_failure_cannot_trigger_another_dispatch(chain, monkeypatch, reject_admission):
    from app.agent.model import ModelAccountingError
    from app.db import ProviderQuota
    from app.provider_quota import identity
    calls = transport(monkeypatch, success())
    phases = []

    def account(prompt, completion, latency, reserve, receipt):
        phases.append(reserve)
        if reserve == reject_admission:
            raise TimeoutError("ledger failed")
        return prompt, completion

    with pytest.raises(ModelAccountingError):
        await ModelClient().request("verify", {}, Reply, account)
    assert calls == ([] if reject_admission else ["groq.test"])
    assert phases == ([True] if reject_admission else [True, False])
    with transaction() as session:
        quota = session.get(ProviderQuota, identity(chain.groq_base_url, chain.groq_api_key.get_secret_value()))
        assert (quota.requests, quota.tokens) == ((0, 0) if reject_admission else (1, 15))


async def test_refusal_with_invalid_usage_keeps_estimate_without_retry(chain, monkeypatch):
    response = httpx.Response(200, json={
        "choices": [{"message": {"refusal": "private diagnostic"}}],
        "usage": {"prompt_tokens": -1},
    })
    calls = transport(monkeypatch, response, success())
    model = ModelClient()
    with pytest.raises(ModelRefusal):
        await model.request("verify", {}, Reply, lambda *args: (1, 1))
    assert calls == ["groq.test"]
    assert model.usage_totals["estimated_input"] > 0
    assert model.usage_totals["estimated_output"] > 0


@pytest.mark.parametrize("failure", [TimeoutError, ValueError])
async def test_quota_settlement_failure_cannot_trigger_another_dispatch(chain, monkeypatch, failure):
    from app.agent.model import ModelAccountingError
    calls = transport(monkeypatch, success(), success())

    def fail(*args):
        raise failure("quota ledger failed")

    monkeypatch.setattr("app.provider_quota.settle", fail)
    model = ModelClient()
    with pytest.raises(ModelAccountingError):
        await model.request("verify", {}, Reply, lambda *args: (1, 1))
    assert calls == ["groq.test"]
    assert model.usage_totals["estimated_input"] == model.usage_totals["estimated_output"] == 0


async def test_estimated_output_tracks_verification_reservation_below_global_ceiling(chain, monkeypatch):
    monkeypatch.setattr(chain, "ai_max_output_tokens", 2200)
    transport(monkeypatch, httpx.Response(200, json={
        "choices": [{"message": {"content": '{"status":"ok"}'}}], "usage": {"prompt_tokens": 16},
    }))
    reservations = []

    def account(prompt, completion, latency, reserve, receipt):
        if reserve:
            reservations.append(completion)
        return prompt, completion

    model = ModelClient()
    await model.request("verify", {}, Reply, account)
    assert reservations == [2048]
    assert model.usage_totals["estimated_output"] == reservations[0]
    assert model.usage_totals["reported_input"] == 16
