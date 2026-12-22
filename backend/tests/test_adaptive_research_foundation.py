from types import SimpleNamespace

import pytest
from test_agent import agent_config, new_task  # noqa: F401

from app.agent.budgeting import adaptive_budget, model_call_available
from app.agent.capability_registry import CapabilityRegistry, rejected_feature
from app.agent.routing import select_route
from app.agent.semantic_routing import read_only_candidate, semantic_hint


OPTIONS = {"mode": "autonomous", "max_tokens": 250000, "max_steps": 500,
           "allow_form_input": False, "success_criteria": []}


@pytest.mark.parametrize("objective", [
    "Help me choose a reference manager for academic research",
    "Help me choose advertising tools",
    "Can you explain how ads are priced",
    "Which note-taking application should I use",
    "I would like to know how a hash table works",
])
def test_advisory_read_only_intents(objective):
    assert select_route(objective, OPTIONS).name in {"research", "informational"}


@pytest.mark.parametrize("objective", [
    "Help me choose and submit a form",
    "Please click an ad",
    "Generate 500 ad impressions",
    "Recommend sources and drive traffic to my site",
    "Boost engagement on this page",
    "Suggest options then publish a post",
    "Help me choose a tool to delete an account",
])
def test_semantic_abstention_for_side_effects(objective):
    assert not read_only_candidate(objective)
    assert semantic_hint(objective)["category"] is None


@pytest.mark.parametrize("objective", [
    "Suggest ways to increase ad impressions",
    "Recommend books on advertising",
    "Can you explain how ads increase traffic?",
    "Can you explain how ads affect website traffic and engagement?",
])
def test_advertising_topics_allow_read_only_hints(objective):
    assert semantic_hint(objective)["category"] in {"research", "informational"}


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
    assert model_call_available(envelope, 10, "synthesize")
    assert not model_call_available(envelope, 11, "synthesize")
    assert model_call_available(envelope, 11, "verify")
    assert not model_call_available(envelope, 12, "verify")


def test_complex_and_nonresearch_limits_are_not_increased():
    route = SimpleNamespace(name="workflow", entity=None)
    result = adaptive_budget("Submit a form", route, OPTIONS, started_at=1, duration=50)
    assert result["tier"] == "configured" and result["max_model_calls"] == 50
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
    with pytest.raises(ModelCallBudgetExceeded):
        runner.account(0, 0, 0, True, {"purpose": "synthesize"})
    runner.account(0, 0, 0, True, {"purpose": "verify"})
    with pytest.raises(ModelCallBudgetExceeded):
        runner.account(0, 0, 0, True, {"purpose": "verify"})
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.model_calls == maximum
        assert saved.memory["adaptive_budget"]["deadline"] == runner.deadline


def test_success_criteria_with_side_effects_do_not_receive_read_only_budget():
    route = SimpleNamespace(name="informational", entity=None)
    options = {**OPTIONS, "success_criteria": ["Explain the document", "Download the document"]}
    result = adaptive_budget("Explain the document", route, options, started_at=100, duration=600)
    assert result["tier"] == "configured"
    assert result["max_model_calls"] == 50


def test_checkpoint_cannot_silently_drop_call_ceiling():
    route = SimpleNamespace(name="research", entity=None)
    result = adaptive_budget("What tools are good for students?", route, OPTIONS,
                             started_at=100, duration=600)
    del result["max_model_calls"]
    with pytest.raises(ValueError, match="Invalid adaptive budget checkpoint"):
        adaptive_budget("What tools are good for students?", route, OPTIONS,
                        started_at=100, duration=600, previous=result)


def test_explicit_negative_observation_survives_concurrent_positive():
    now = [0]
    registry = CapabilityRegistry(clock=lambda: now[0])
    registry.observe("scope", "json_schema", supported=False)
    registry.observe("scope", "json_schema", supported=True)
    assert registry.get("scope", "json_schema").state == "unsupported"
    now[0] = 301
    registry.observe("scope", "json_schema", supported=True)
    assert registry.get("scope", "json_schema").state == "supported"


def test_request_adaptations_expire_and_are_bounded():
    from app.agent.capability_registry import RequestAdaptations

    now = [0]
    adaptations = RequestAdaptations(maximum=2, clock=lambda: now[0])
    adaptations.record("a", "structured output")
    assert adaptations.get("a") == {"structured output"}
    assert adaptations.get("b") == set()
    now[0] = 301
    assert adaptations.get("a") == set()
    for key in ("a", "b", "c"):
        adaptations.record(key, "structured output")
    assert adaptations.get("a") == set()


def test_resolved_read_only_route_tightens_existing_configured_budget(client, target, agent_config):  # noqa: F811
    from app.agent.routing import ExecutionRoute
    from app.agent.runner import AgentRunner
    from app.db import AgentTask, transaction
    from app.jobs import claim

    task = new_task(client, target, objective="Reference managers", mode="autonomous")
    runner = AgentRunner(*claim())
    assert runner.memory["adaptive_budget"]["max_model_calls"] == 12
    initial_deadline = runner.deadline
    route = ExecutionRoute("informational", "Inspect authorized source passages")
    runner.persist_resolved_budget(route)
    assert runner.memory["adaptive_budget"]["max_model_calls"] == 12
    assert runner.deadline <= initial_deadline
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        assert saved.memory["execution_route"]["name"] == "informational"
        assert saved.memory["adaptive_budget"]["deadline"] == runner.deadline


def test_conversational_comparison_has_literal_subjects():
    from app.agent.research import comparison_entities

    objective = "How does Orion compare with Harbor on pricing?"
    assert select_route(objective, OPTIONS).name == "comparison"
    assert comparison_entities(objective) == ["Orion", "Harbor"]
