"""Runner-level accounting for operator purpose selection, cancellation and recovery."""

import asyncio

import httpx
import pytest

from app.agent.capabilities import WireProfile
from app.agent.model import ModelBudgetExceeded
from app.agent.runner import AgentRunner
from app.db import AgentTask, ProviderQuota, transaction
from app.jobs import claim
from app.provider_quota import identity
from test_agent import new_task
from test_cloud_failover import Reply, success
from test_reviewed_routing import chain, cloud, transport  # noqa: F401


async def test_purpose_specific_selection_does_not_spend_other_tasks_reserves(client, target, chain, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chain, "ai_wire_profiles", {"groq:primary": WireProfile(allowed_purposes=("route",))})
    task = new_task(client, target)
    lease = claim()
    runner = AgentRunner(*lease)
    calls = transport(monkeypatch, success(), success())
    await runner.ask_model("verify", {}, Reply)
    assert calls == ["openrouter.test"]
    assert runner.model.active_provider_index == 0 and not runner.model.fallback_active
    assert not getattr(runner, "fallback_notified", 0)
    for active in (runner, AgentRunner(*lease)):
        with pytest.raises(ModelBudgetExceeded) as caught:
            active.account(active.options["max_tokens"] - 15, 0, 0, True, {"provider_index": 0, "purpose": "route"})
        assert caught.value.available_tokens == active.options["max_tokens"] - 15 - chain.agent_fallback_tokens
    await runner.ask_model("route", {}, Reply)
    assert calls == ["openrouter.test", "groq.test"]
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.model_calls == 2 and saved.prompt_tokens + saved.completion_tokens == 30
        assert saved.memory["model_requests"][0]["routing"] == {
            "source": "capability", "eligible_deployments": 1, "local_only": False,
        }


async def test_persisted_admission_survives_interruption_before_wire(client, target, chain, monkeypatch):  # noqa: F811
    task = new_task(client, target)
    lease = claim()
    runner = AgentRunner(*lease)
    sent = transport(monkeypatch, success())
    reserved = []

    def interrupt(*args):
        reserved.append(runner.account(*args))
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await runner.model.request("verify", {}, Reply, interrupt)
    assert not sent and len(reserved) == 1
    used = sum(reserved[0])
    restored = AgentRunner(*lease)
    assert restored.deadline == runner.deadline
    remaining = restored.options["max_tokens"] - used
    with pytest.raises(ModelBudgetExceeded):
        restored.account(remaining + 1, 0, 0, True, {"provider_index": 1, "purpose": "verify"})
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.model_calls == 1 and saved.prompt_tokens + saved.completion_tokens == used
        key = identity(chain.groq_base_url, chain.groq_api_key.get_secret_value())
        quota = session.get(ProviderQuota, key)
        assert quota.tokens == quota.requests == 0


async def test_schema_retry_protects_fallback_for_both_admissions_and_after_restore(client, target, chain, monkeypatch):  # noqa: F811
    chain.ai_provider_order = "groq,openrouter,google"
    monkeypatch.setattr(chain, "ai_wire_profiles", {
        "groq:primary": WireProfile(allowed_purposes=("route",)),
        "openrouter:router": WireProfile(response="schema"),
    })
    task = new_task(client, target)
    lease = claim()
    runner = AgentRunner(*lease)
    error = {"error": {"message": "unsupported response_format json_schema"}}
    calls = transport(monkeypatch, httpx.Response(422, json=error), success())
    admissions = []

    def account(prompt, completion, latency, reserve, receipt):
        if reserve:
            admissions.append(receipt)
            # Neither the failed schema attempt nor the corrected request is a handoff.
            maximum = runner.options["max_tokens"]
            with pytest.raises(ModelBudgetExceeded) as blocked:
                runner.account(maximum, 0, 0, True, receipt)
            assert blocked.value.available_tokens == maximum - chain.agent_fallback_tokens
        return runner.account(prompt, completion, latency, reserve, receipt)

    await runner.model.request("verify", {}, Reply, account)
    assert calls == ["openrouter.test", "openrouter.test"]
    assert len(admissions) == 2
    assert all(r["primary_attempt"] and r["routing"]["source"] == "capability" for r in admissions)
    restored = AgentRunner(*lease)
    maximum = restored.options["max_tokens"]
    with pytest.raises(ModelBudgetExceeded) as blocked:
        restored.account(maximum, 0, 0, True, {"provider_index": 0, "purpose": "route"})
    assert blocked.value.available_tokens == maximum - 15 - chain.agent_fallback_tokens
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.model_calls == 2 and saved.prompt_tokens + saved.completion_tokens == 15
