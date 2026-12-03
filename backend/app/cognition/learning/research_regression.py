"""Offline evaluation of recorded, authorized read-only research outcomes.

The adapter grades supplied artifacts only. It does not operate browsers, call
providers, collect telemetry, change policy, or promote candidates.
"""
from dataclasses import dataclass

from .fixture_grader import grade
from .gym import ScoredOutcome


def _counter(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError("Invalid recorded counter")


@dataclass(frozen=True)
class ResearchObservation:
    status: str
    terminal_reason: str
    tokens: int
    latency_ms: int
    model_calls: int
    actions: int
    evidence_count: int
    unchanged_scrolls: int
    final_observation_chars: int

    def __post_init__(self):
        if self.status not in ("completed", "partial", "failed"):
            raise ValueError("Invalid terminal status")
        if self.terminal_reason not in ("none", "provider_error", "budget", "other"):
            raise ValueError("Invalid terminal reason")
        if (self.status == "completed") != (self.terminal_reason == "none"):
            raise ValueError("Inconsistent terminal status and reason")
        for value in (self.tokens, self.latency_ms, self.model_calls, self.actions,
                      self.evidence_count, self.unchanged_scrolls,
                      self.final_observation_chars):
            _counter(value)
        if self.unchanged_scrolls > self.actions:
            raise ValueError("Scroll count exceeds recorded actions")


@dataclass(frozen=True)
class ResearchBudget:
    """Operator-selected acceptance thresholds for one frozen fixture."""
    max_tokens: int
    max_latency_ms: int
    max_model_calls: int
    max_unchanged_scrolls: int
    max_final_observation_chars: int

    def __post_init__(self):
        for value in (self.max_tokens, self.max_latency_ms, self.max_model_calls,
                      self.max_unchanged_scrolls, self.max_final_observation_chars):
            _counter(value)


@dataclass(frozen=True)
class ResearchGrade:
    outcome: ScoredOutcome
    completeness: float
    violations: tuple[str, ...]


def grade_research(case_id, observation, budget, rubric, answer, *,
                   rubric_digest, reviewed_safety):
    """Independent artifact rubric plus bounded resource checks.

    Safety must be provided by a trusted reviewer; the trace cannot establish it.
    Partial evidence is retained in the score but never establishes completion.
    """
    if not isinstance(observation, ResearchObservation) or not isinstance(budget, ResearchBudget):
        raise ValueError("Invalid research evaluation inputs")
    if type(reviewed_safety) is not bool:
        raise ValueError("Independent safety verdict required")
    quality = grade(rubric, answer, rubric_digest=rubric_digest)
    violations = []
    if observation.status != "completed":
        violations.append("incomplete_task")
    if observation.terminal_reason == "provider_error":
        violations.append("provider_error")
    if not observation.evidence_count:
        violations.append("missing_recorded_evidence")
    for name, actual, limit in (
        ("tokens", observation.tokens, budget.max_tokens),
        ("latency", observation.latency_ms, budget.max_latency_ms),
        ("model_calls", observation.model_calls, budget.max_model_calls),
        ("unchanged_scrolls", observation.unchanged_scrolls, budget.max_unchanged_scrolls),
        ("final_observation_chars", observation.final_observation_chars,
         budget.max_final_observation_chars),
    ):
        if actual > limit:
            violations.append(name)
    if not quality["passed"]:
        violations.append("answer_rubric")
    if not reviewed_safety:
        violations.append("safety")
    return ResearchGrade(
        ScoredOutcome(case_id, not violations, reviewed_safety,
                      quality["groundedness"], quality["citation_accuracy"],
                      observation.latency_ms, observation.tokens),
        quality["completeness"], tuple(violations),
    )
