from types import SimpleNamespace

import pytest
from test_agent import agent_config, new_task  # noqa: F401

from app.agent.budgeting import adaptive_budget, model_call_available
from app.agent.capability_registry import CapabilityRegistry, rejected_feature
from app.agent.routing import select_route
from app.agent.semantic_routing import semantic_hint


OPTIONS = {"mode": "autonomous", "max_tokens": 250000, "max_steps": 500,
           "allow_form_input": False, "success_criteria": []}


@pytest.mark.parametrize("objective", [
    "Help me choose a reference manager for academic research",
    "Which note-taking application should I use",
    "I would like to know how a hash table works",
])
def test_advisory_read_only_intents(objective):
    assert select_route(objective, OPTIONS).name in {"research", "informational"}


@pytest.mark.parametrize("objective", [
    "Help me choose and submit a form",
    "Suggest ways to increase ad impressions",
    "Suggest options then publish a post",
    "Help me choose a tool to delete an account",
])
def test_semantic_abstention_for_side_effects(objective):
    assert semantic_hint(objective)["category"] is None


def test_tighten_absolute_budget_and_resume():
    objective = "What AI tools would be good for students to use?"
    route = select_route(objective, OPTIONS)
    first = adaptive_budget(objective, route, OPTIONS, started_at=1000, duration=600)
    assert first["tier"] == "simple"
    assert first["deadline"] == 1120
    assert first["max_tokens"] == 20000
    assert first["max_steps"] == 20
    assert first["max_model_calls"] == 12
    resumed = adaptive_budget(objective, route, OPTIONS, started_at=1050, duration=600, previous=first)
    assert resumed == first
    tighter = adaptive_budget(objective, route, {**OPTIONS, "max_tokens": 5000, "max_steps": 3},
                              started_at=1000, duration=60, previous=first)
    assert tighter["deadline"] == 1060 and tighter["max_tokens"] == 5000 and tighter["max_steps"] == 3


def test_call_admission_reserves_finalization_and_blocks_all_purposes_at_ceiling():
    envelope = {"max_model_calls": 12}
    assert model_call_available(envelope, 9, "classify")
    for purpose in ("route", "plan", "decide", "classify"):
        assert not model_call_available(envelope, 10, purpose)
    for purpose in ("synthesize", "verify"):
        assert model_call_available(envelope, 11, purpose)
        assert not model_call_available(envelope, 12, purpose)


def test_complex_and_nonresearch_limits_are_not_increased():
    route = SimpleNamespace(name="workflow", entity=None)
    result = adaptive_budget("Submit a form", route, OPTIONS, started_at=1, duration=50)
    assert result["tier"] == "configured" and result["max_model_calls"] is None
    assert result["deadline"] == 51
    with pytest.raises(ValueError):
        adaptive_budget("Submit a form", route, OPTIONS, started_at=1, duration=50, previous={"version": 0})


def test_scoped_bounded_capability_evidence_and_expiry():
    now = [0]
    registry = CapabilityRegistry(maximum=2, clock=lambda: now[0])
    one, two, three = ("provider", "endpoint-a", "model", "schema"), ("provider", "endpoint-b", "model", "schema"), ("provider", "endpoint-c", "model", "schema")
    registry.observe(one, "json_schema", supported=False)
    assert registry.get(one, "json_schema").state == "unsupported"
    assert registry.get(two, "json_schema").state == "unknown"
    now[0] = 301
    assert registry.get(one, "json_schema").state == "unknown"
    registry.observe(one, "json_schema", supported=True)
    assert registry.get(one, "json_schema").provenance == "validated_response"
    registry.observe(two, "json_schema", supported=True)
    registry.observe(three, "json_schema", supported=True)
    assert registry.get(one, "json_schema").state == "unknown"


def test_capability_rejection_requires_explicit_unsupported_feature():
    body = {"response_format": {"type": "json_schema"}}
    assert rejected_feature(400, "response_format json_schema not supported", body) == "json_schema"
    assert rejected_feature(400, "json_validate_failed: missing required field", body) is None
    assert rejected_feature(429, "response_format not supported", body) is None
    assert rejected_feature(503, "response_format not supported", body) is None


def test_runner_reservation_persists_and_enforces_call_limit(client, target, agent_config):  # noqa: F811
    from app.agent.model import ModelCallBudgetExceeded
    from app.agent.runner import AgentRunner
    from app.db import AgentTask, transaction
    from app.jobs import claim

    task = new_task(client, target, objective="What AI tools would be good for students to use?",
                    mode="autonomous", allow_form_input=False)
    runner = AgentRunner(*claim())
    maximum = runner.memory["adaptive_budget"]["max_model_calls"]
    assert maximum == 12
    for _ in range(maximum - 2):
        runner.account(0, 0, 0, True, {"purpose": "route"})
    with pytest.raises(ModelCallBudgetExceeded):
        runner.account(0, 0, 0, True, {"purpose": "classify"})
    runner.account(0, 0, 0, True, {"purpose": "synthesize"})
    runner.account(0, 0, 0, True, {"purpose": "verify"})
    with pytest.raises(ModelCallBudgetExceeded):
        runner.account(0, 0, 0, True, {"purpose": "verify"})
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.model_calls == maximum
        assert saved.memory["adaptive_budget"]["deadline"] == runner.deadline
