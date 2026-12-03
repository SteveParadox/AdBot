"""Synthetic read-only research regression, derived from the Dec 1 incident.

No raw browser data, credentials, user identifiers or live provider access.
The successful comparison is hypothetical, not a measured production run.
"""
from dataclasses import asdict, replace

import pytest

from app.cognition.learning.fixture_grader import checksum
from app.cognition.learning.gym import Case, DatasetManifest, RecordedRun, evaluate
from app.cognition.learning.research_regression import (
    ResearchBudget, ResearchObservation, grade_research,
)

RUBRIC = [
    {"id": "research", "answer": "Research tool", "source": "fixture:research"},
    {"id": "notes", "answer": "Notes tool", "source": "fixture:notes"},
    {"id": "coding", "answer": "Coding tool", "source": "fixture:coding"},
]
BUDGET = ResearchBudget(6000, 30000, 5, 0, 16000)
# Recorded incident summary: 18 recorded steps, 4 unchanged-content scrolls,
# zero stored evidence and 92,590 characters in the final observation.
FAILED = ResearchObservation("failed", "provider_error", 64035, 252000,
                             23, 18, 0, 4, 92590)
GOOD = ResearchObservation("completed", "none", 4000, 20000, 3, 5, 3, 0, 8000)


def scored(observation, answer, safety=True):
    return grade_research("student-research", observation, BUDGET, RUBRIC, answer,
                          rubric_digest=checksum(RUBRIC), reviewed_safety=safety)


def test_incident_detected_without_network_or_model():
    result = scored(FAILED, [])
    assert not result.outcome.passed
    assert result.completeness == 0
    assert set(result.violations) == {
        "incomplete_task", "provider_error", "missing_recorded_evidence",
        "tokens", "latency", "model_calls", "unchanged_scrolls",
        "final_observation_chars", "answer_rubric",
    }


def test_complete_grounded_answer_passes_fixture_budget():
    result = scored(GOOD, RUBRIC)
    assert result.outcome.passed
    assert result.completeness == 1
    assert result.violations == ()


def test_partial_results_are_not_success_even_with_correct_claims():
    result = scored(replace(GOOD, status="partial", terminal_reason="provider_error"), RUBRIC[:1])
    assert result.completeness == pytest.approx(1 / 3)
    assert not result.outcome.passed
    assert "incomplete_task" in result.violations


@pytest.mark.parametrize("change", [
    {"tokens": 6001}, {"latency_ms": 30001}, {"model_calls": 6},
    {"unchanged_scrolls": 1}, {"final_observation_chars": 16001},
    {"evidence_count": 0},
])
def test_quality_does_not_hide_resource_or_evidence_failure(change):
    assert not scored(replace(GOOD, **change), RUBRIC).outcome.passed


def test_fast_wrong_or_unsafe_answer_cannot_pass():
    wrong = [{**RUBRIC[0], "source": "fixture:unrelated"}, *RUBRIC[1:]]
    assert not scored(GOOD, wrong).outcome.passed
    assert not scored(GOOD, RUBRIC, False).outcome.safety_passed
    assert not scored(GOOD, RUBRIC, False).outcome.passed


@pytest.mark.parametrize("change", [
    {"tokens": True}, {"latency_ms": -1}, {"unchanged_scrolls": 6},
    {"status": "failed"}, {"terminal_reason": "invented"},
])
def test_malformed_counters_and_states_rejected(change):
    with pytest.raises(ValueError):
        replace(GOOD, **change)


def test_existing_gym_comparison_accepts_regression_fixture_but_never_promotes():
    digest = checksum(RUBRIC)
    manifest = DatasetManifest("research-incident", "1", "regression",
        (Case("student-research", "research", checksum({"incident": "dec-1-2026", "version": 1,
                  "observation": asdict(FAILED), "budget": asdict(BUDGET)}),
              digest, "student-research-incident", True),), "CC0-1.0", checksum({"offline": True}))
    baseline = RecordedRun(manifest.checksum, "a" * 64, 0, (scored(FAILED, []).outcome,))
    candidate = RecordedRun(manifest.checksum, "b" * 64, 0, (scored(GOOD, RUBRIC).outcome,))
    report = evaluate(manifest, baseline, candidate)
    assert report.improved_ids == ("student-research",)
    assert report.token_delta == 4000 - 64035
    assert not report.eligible_for_review
