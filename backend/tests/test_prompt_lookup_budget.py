"""Regression coverage for bounded prompt retrieval and legacy budget recovery."""
import pytest

from app.agent.budgeting import adaptive_budget, model_call_available
from app.agent.routing import execution_intent, select_route

OPTIONS = {"mode": "autonomous", "allow_form_input": False,
           "output_format": "answer", "max_tokens": 250000, "max_steps": 500}


@pytest.mark.parametrize("objective", [
    "Give me a prompt for texting my girlfriend",
    "Find a prompt for writing an anniversary message",
    "I need a good prompt for relationship texting",
    "Recommend a prompt for study planning",
])
def test_prompt_lookup_enters_evidence_route(objective):
    route = select_route(objective, OPTIONS)
    assert route.name == "informational"
    assert execution_intent(objective)["category"] == "search"
    envelope = adaptive_budget(objective, route, OPTIONS, started_at=100, duration=900)
    assert envelope["max_tokens"] == 12000
    assert envelope["max_steps"] == 8
    assert envelope["max_model_calls"] == 6
    assert envelope["deadline"] == 220


@pytest.mark.parametrize("objective", [
    "Write a prompt for a birthday card",
    "Find a prompt and then send it",
    "Find all prompts",
])
def test_prompt_lookup_does_not_override_other_operations(objective):
    from app.agent.routing import prompt_lookup
    assert not prompt_lookup(objective)


def test_legacy_unlimited_budget_is_tightened_and_cannot_expand():
    objective = "Open the dashboard"
    route = select_route(objective, OPTIONS)
    old = {"version": 1, "tier": "configured", "max_tokens": 100000,
           "max_steps": 100, "deadline": 500, "max_model_calls": None}
    result = adaptive_budget(objective, route, OPTIONS, started_at=100,
                             duration=900, previous=old)
    assert result["max_model_calls"] == 50
    assert result["deadline"] == 500
    assert result["max_tokens"] == 100000
    assert model_call_available(result, 49, "decide")
    assert not model_call_available(result, 50, "decide")
    result["max_model_calls"] = 3
    assert adaptive_budget(objective, route, OPTIONS, started_at=100,
                           duration=900, previous=result)["max_model_calls"] == 3


def test_retrieval_reserves_finalization_admissions():
    objective = "Find a prompt for a birthday card"
    result = adaptive_budget(objective, select_route(objective, OPTIONS), OPTIONS,
                             started_at=100, duration=900)
    assert not model_call_available(result, 4, "decide")
    assert model_call_available(result, 4, "synthesize")
    assert model_call_available(result, 5, "verify")
    assert not model_call_available(result, 6, "verify")


def test_comprehensive_prompt_lookup_keeps_complex_budget():
    objective = "Find a prompt for comprehensive study planning"
    route = select_route(objective, OPTIONS)
    envelope = adaptive_budget(objective, route, OPTIONS, started_at=100, duration=900)
    assert envelope["tier"] == "complex"
    assert envelope["max_model_calls"] == 48
