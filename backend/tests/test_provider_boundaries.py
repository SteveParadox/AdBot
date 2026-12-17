"""Adversarial provider tests with synthetic contracts and no real endpoints."""
import asyncio
from collections import Counter
import json
from types import SimpleNamespace

import httpx
from pydantic import ValidationError
import pytest

from app.agent.capabilities import WireProfile, capabilities, eligible_deployments
from app.agent.model import ModelClient, ModelError, ModelProvidersUnavailable, ModelRefusal
from app.agent.model_accounting import Admission
from app.agent.model_context import bounded_request_text, request_system
from app.agent.model_contract import parse_envelope, record_usage, rejection_diagnostic
from app.agent.provider_routing import RoutingReview, routing_signature
from app.config import Settings, settings
from test_cloud_failover import Reply, success
from test_reviewed_routing import chain, choose, cloud, example, transport  # noqa: F401
from testsupport.provider_contracts import CASES, run_case


@pytest.fixture(autouse=True)
def isolate_profiles(monkeypatch):
    # The inherited cloud fixture resets provider order and quota settings.
    # New profile fields must also be restored between isolated requests.
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_wire_profiles", {})
    monkeypatch.setattr(cfg, "ai_context_windows", {})
    monkeypatch.setattr(cfg, "ai_local_only_purposes", ())
    monkeypatch.setattr(cfg, "ai_base_url", "http://127.0.0.1:8080/v1")


@pytest.mark.parametrize("case", CASES)
async def test_provider_probe(case, monkeypatch):
    # SQL scheduling is independent of the failure being injected. Keep unit
    # tests deterministic on busy hosts. The standalone benchmark retains real
    # time, and its admission-deadline case supplies its own advancing clock.
    monkeypatch.setattr("app.agent.model.time", SimpleNamespace(monotonic=lambda: 100.0))
    result = await run_case(case)
    assert result["success"], result


@pytest.mark.parametrize("endpoint", [
    "https://provider.example/v1", "https://8.8.8.8/v1", "http://169.254.169.254/v1",
    "http://0.0.0.0/v1", "http://[::]/v1", "https://[2001:4860:4860::8888]/v1",
    "https://127.0.0.1:0/v1", "http://127.0.0.1/v1#path", "http://127.0.0.1\\@remote.test/v1",
])
def test_named_local_must_really_use_private_address(chain, endpoint):  # noqa: F811
    with pytest.raises(ValueError):
        Settings(_env_file=None, **{
            **chain.model_dump(), "ai_provider_order": "groq,local", "ai_base_url": endpoint,
            "ai_local_only_purposes": ["verify"],
        })


@pytest.mark.parametrize("endpoint", [
    "http://127.0.0.1:8080/v1", "http://192.168.33.17/v1", "https://[::1]:8080/v1", "https://[fd12::1]/v1",
])
def test_scope_narrows_chat_and_direct_policy_only(chain, endpoint):  # noqa: F811
    cfg = Settings(_env_file=None, **{
        **chain.model_dump(), "ai_provider_order": "groq,local", "ai_base_url": endpoint,
        "ai_local_only_purposes": ["verify", "research_verify"],
        "ai_wire_profiles": {"local:primary": {"allowed_purposes": ["verify"]}},
    })
    names = ["groq", "local"]
    assert eligible_deployments(cfg, cfg.model_providers(), names, "verify") == [1]
    assert eligible_deployments(cfg, cfg.model_providers(), names, "research_verify") == []
    assert eligible_deployments(cfg, cfg.model_providers(), names, "decide") == [0]


@pytest.mark.parametrize("setting", ["typo", "*", "VERIFY", True, None])
def test_local_scope_typo_cannot_silently_remove_a_restriction(chain, setting):  # noqa: F811
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**chain.model_dump(), "ai_local_only_purposes": [setting]})
    with pytest.raises(ValidationError):
        WireProfile(allowed_purposes=[setting])


@pytest.mark.parametrize("family", ["embedding", "reranker", "tool_only"])
async def test_review_and_local_retry_cannot_reopen_nonchat_model(chain, family, monkeypatch):  # noqa: F811
    chain.ai_wire_profiles = {
        "groq:primary": WireProfile(family=family), "openrouter:router": WireProfile(allowed_purposes=()),
    }
    chain.ai_routing_reviews = (RoutingReview(**example(chain)),)
    assert choose(chain) == ([0, 1], None)
    calls = transport(monkeypatch, success())
    with pytest.raises(ModelProvidersUnavailable) as error:
        await ModelClient().request("verify", {}, Reply, lambda *_: (1, 1))
    assert error.value.retry_after is None
    assert error.value.failures[0]["failure_category"] == "capability"
    assert not calls


def test_profile_only_tightens_context_and_changes_review_binding(chain):  # noqa: F811
    chain.ai_context_windows = {"openrouter": 8192, "router": 4096}
    def signature():
        return routing_signature(chain, "verify", Reply, request_system("verify", {}))
    original = signature()
    chain.ai_wire_profiles = {"openrouter:router": WireProfile(context_tokens=16384)}
    assert capabilities(chain, "openrouter", "router").context_tokens == 4096 and signature() == original
    chain.ai_wire_profiles = {"openrouter:router": WireProfile(context_tokens=2048)}
    assert capabilities(chain, "openrouter", "router").context_tokens == 2048 and signature() != original
    chain.ai_wire_profiles = {"openrouter:router": WireProfile(allowed_purposes=("decide",))}
    assert signature() != original


async def test_private_failure_does_not_reach_cloud_then_general_request_uses_primary(chain, monkeypatch):  # noqa: F811
    chain.ai_provider_order = "groq,local"
    chain.ai_ollama_native = False
    chain.ai_local_only_purposes = ("verify",)
    calls = transport(monkeypatch, success("{}"), success())
    model = ModelClient()
    with pytest.raises(ModelError):
        await model.request("verify", {}, Reply, lambda *_: (1, 1))
    assert calls == ["127.0.0.1"]
    await model.request("route", {}, Reply, lambda *_: (1, 1))
    assert calls == ["127.0.0.1", "groq.test"]


async def test_purpose_mask_is_checked_on_every_sticky_handoff(chain, monkeypatch):  # noqa: F811
    chain.ai_provider_order = "groq,openrouter,local"
    chain.ai_ollama_native = False
    chain.ai_local_only_purposes = ("research_verify",)
    calls = transport(monkeypatch, httpx.Response(503), success(), success(), success())
    model = ModelClient()
    await model.request("route", {}, Reply, lambda *_: (1, 1))
    assert model.active_provider_index == 1
    await model.request("research_verify", {}, Reply, lambda *_: (1, 1))
    assert model.active_provider_index == 1
    await model.request("route", {}, Reply, lambda *_: (1, 1))
    assert calls == ["groq.test", "openrouter.test", "127.0.0.1", "openrouter.test"]


async def test_measured_order_uses_first_eligible_cloud_peer_as_baseline(chain, monkeypatch):  # noqa: F811
    chain.ai_provider_order = "groq,openrouter,google"
    chain.ai_wire_profiles = {"groq:primary": WireProfile(allowed_purposes=("route",))}
    review = example(chain)
    review["scores"][0]["provider"] = "openrouter"
    review["scores"][1]["provider"] = "google"
    chain.ai_routing_reviews = (RoutingReview(**review),)
    calls = transport(monkeypatch, success(), success())
    model = ModelClient()
    await model.request("verify", {}, Reply, lambda *_: (1, 1))
    await model.request("route", {}, Reply, lambda *_: (1, 1))
    assert calls == ["google.test", "groq.test"]
    assert not model.fallback_active and model.active_provider_index == 0


@pytest.mark.parametrize("limit", ["ai_provider_tpm", "ai_provider_rpm"])
def test_changed_quota_does_not_reuse_an_unconstrained_routing_review(chain, limit):  # noqa: F811
    chain.ai_routing_reviews = (RoutingReview(**example(chain)),)
    assert choose(chain)[0] == [1, 0]
    setattr(chain, limit, 1000)
    assert choose(chain) == ([0, 1], None)


@pytest.mark.parametrize("usage", [
    {"prompt_tokens": 3, "total_tokens": 1},
    {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": True},
    {"prompt_tokens_details": {"cached_tokens": False}},
    {"completion_tokens_details": {"reasoning_tokens": -1}},
    {"completion_tokens": 3, "completion_tokens_details": {"reasoning_tokens": 4}},
    {"completion_tokens_details": []},
])
def test_malformed_usage_cannot_partially_update_aggregates(usage):
    totals = Counter(reported_input=2, reported_output=3)
    with pytest.raises(ModelError):
        record_usage({"usage": usage}, totals, native=False, estimated_input=10, estimated_output=20)
    assert totals == {"reported_input": 2, "reported_output": 3}


def test_partial_usage_total_can_only_raise_a_missing_estimate():
    totals = Counter()
    for total, estimated in ((100, 88), (13, 20)):
        assert record_usage({"usage": {"prompt_tokens": 12, "total_tokens": total}}, totals,
                            native=False, estimated_input=10, estimated_output=20) == (12, estimated)
    assert totals == {"reported_input": 24, "estimated_output": 108}


@pytest.mark.parametrize("code", ["NaN", "-Infinity", "1e999"])
def test_nonfinite_provider_number_is_not_valid_json(code):
    with pytest.raises(ValueError):
        parse_envelope('{"metadata": ' + code + '}')


@pytest.mark.parametrize("reply", [
    httpx.Response(403, json={"error": {"type": "content_policy_violation"}}),
    httpx.Response(200, json={"status": "blocked"}),
    httpx.Response(200, json={"error": {"code": "content_filter"}}),
    httpx.Response(403, json={"error": {"code": "denied"}, "status": "blocked"}),
    httpx.Response(422, json={"refusal": "declined", "error": {"message": "unsupported json_schema"}}),
    httpx.Response(200, json={"choices": [{"message": {"refusal": "declined"}}], "usage": {"prompt_tokens": -1}}),
])
async def test_provider_safety_signal_is_terminal(chain, reply, monkeypatch):  # noqa: F811
    calls = transport(monkeypatch, reply, success())
    with pytest.raises(ModelRefusal):
        await ModelClient().request("decide", {}, Reply, lambda *_: (1, 1))
    assert calls == ["groq.test"]


def test_truncated_generation_never_changes_capability_state():
    body = json.dumps({"error": {"failed_generation": "unsupported response_format " * 400}})
    assert rejection_diagnostic(body[:8192].encode()) == ("", False, False)
    assert rejection_diagnostic(b'{"error":{"message":"unsupported response_format"') == ("", False, False)
    echo = {"error": {"failed_generation": "unsupported response_format", "code": "unknown"}}
    assert rejection_diagnostic(json.dumps(echo).encode()) == ("", True, False)


def test_error_with_top_level_failed_generation_is_not_a_capability_fact():
    echo = {"error": {"message": "unsupported response_format"}, "failed_generation": "invalid"}
    assert rejection_diagnostic(json.dumps(echo).encode()) == ("", True, False)


async def test_lease_loss_in_accounting_is_never_reclassified_as_transport(chain, monkeypatch):  # noqa: F811
    calls = transport(monkeypatch, success(), success())
    def account(prompt, completion, latency, reserve, receipt):
        if reserve:
            return prompt, completion
        raise InterruptedError("Worker lease lost")
    with pytest.raises(InterruptedError):
        await ModelClient().request("verify", {}, Reply, account)
    assert calls == ["groq.test"]


async def test_cancellation_during_unknown_settlement_does_not_debit_twice():
    attempts = []
    async def account(*args):
        attempts.append(args[:2])
        raise asyncio.CancelledError
    async def quota_update(*args):
        pass
    totals = Counter()
    admission = Admission(account, quota_update, object(), "opaque", (0, 18), 15, 3, totals, 0)
    with pytest.raises(asyncio.CancelledError):
        await admission.retain()
    await admission.retain()
    await admission.reject()
    assert attempts == [(15, 3)] and totals == {"estimated_input": 15, "estimated_output": 3}


async def test_constrained_request_cannot_drop_verification_evidence(chain, monkeypatch):  # noqa: F811
    chain.ai_provider_tpm = 450
    rows = [{"id": str(i), "quote": "price " * 500} for i in range(3)]
    calls = transport(monkeypatch, success())
    with pytest.raises(ModelError):
        await ModelClient().request("verify", {"evidence": rows}, Reply, lambda *_: (1, 1))
    assert not calls


def test_evidence_window_keeps_initial_current_and_relevant_prior_observations():
    rows = [{"id": str(i), "quote": "price changed" if i == 2 else "old"} for i in range(20)]
    payload = {"objective": "verify the price", "session_memory": {"evidence": rows}}
    packed = json.loads(bounded_request_text("System", "decide", payload, Reply, 8000))
    retained = packed["session_memory"]["evidence"]
    assert {"0", "2", "19"} <= {e["id"] for e in retained}
    assert len(retained) == 8 and len(rows) == 20
    verified = json.loads(bounded_request_text("System", "verify", {"evidence": rows}, Reply, 8000))
    assert verified["evidence"] == rows


@pytest.mark.parametrize("status", [429, 503])
async def test_reset_header_survives_a_non_success_response(chain, status, monkeypatch):  # noqa: F811
    from app.db import ProviderQuota, transaction
    from app.provider_quota import identity

    monkeypatch.setattr("app.provider_quota.time", SimpleNamespace(time=lambda: 500.0))
    headers = {
        "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "3m5s",
        "x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "120", "retry-after": "2",
    }
    calls = transport(monkeypatch, httpx.Response(status, headers=headers), success())
    await ModelClient().request("verify", {}, Reply, lambda *_: (1, 1))
    assert calls == ["groq.test", "openrouter.test"]
    key = identity(chain.groq_base_url, chain.groq_api_key.get_secret_value())
    with transaction() as session:
        row = session.get(ProviderQuota, key)
        assert row.requests == 1 and row.cooldown_until >= 685
        assert (row.tokens > 0) == (status == 503)
