from dataclasses import replace

import pytest

from app.cognition.learning.fixture_grader import checksum, grade
from app.cognition.learning.review import (
    VerifiedFeedback, PromptVersion, CandidateDraft, identify_opportunities, compare_history,
)
from app.cognition.learning.statistics import summarize
from test_adbotgym import manifest, runs, digest


def test_exact_grader_rejects_wrong_citation_and_duplicate_claims():
    expected = [{"id": "a", "answer": "42", "source": "synthetic-source-a"}]
    wrong = [{"id": "a", "answer": "42", "source": "synthetic-source-b"}]
    result = grade(expected, wrong, rubric_digest=checksum(expected))
    assert result["groundedness"] == 1
    assert result["citation_accuracy"] == 0
    assert not result["passed"]
    with pytest.raises(ValueError):
        grade(expected, wrong * 2, rubric_digest=checksum(expected))
    with pytest.raises(ValueError):
        grade(expected, expected, rubric_digest=digest(99))


def test_opportunities_require_distinct_reviewed_tasks_and_owner():
    row = VerifiedFeedback("owner", "task1", "incorrect_citation", digest(1), "user", "reviewer", True)
    assert not identify_opportunities((row, row, row))
    rows = (row, replace(row, task_id="task2"), replace(row, task_id="task3"))
    assert identify_opportunities(rows)[0]["affected_tasks"] == 3
    with pytest.raises(PermissionError):
        identify_opportunities((*rows, replace(row, owner="other")))
    with pytest.raises(ValueError):
        replace(row, reviewed_by="user")


def test_prompt_scope_and_digest():
    prompt = PromptVersion("summary", digest(1), "research_synthesis", "Summarize the evidence.", "author")
    with pytest.raises(ValueError):
        replace(prompt, area="authorization")
    assert prompt.digest != replace(prompt, text="Cite evidence.").digest
    candidate = CandidateDraft(prompt.digest, digest(2), digest(3), "author")
    assert candidate.digest != replace(candidate, dataset_checksum=digest(4)).digest


def test_repeated_seed_statistics_and_mixed_cohorts():
    m = manifest()
    b, c = runs(m)
    summary = summarize(m, ((b, c), (replace(b, seed=1), replace(c, seed=1))))
    assert summary.seeds == 2
    assert summary.mean_success_delta == 19 / 20
    with pytest.raises(ValueError):
        summarize(m, ((b, c), (b, c)))
    row = {"dataset_checksum": m.checksum, "config_digest": b.config_digest,
           "passed": True, "tokens": 50, "latency_ms": 100}
    assert compare_history((row, row))["success_rate"] == 1
    with pytest.raises(ValueError):
        compare_history((row, {**row, "config_digest": c.config_digest}))


def test_conflicting_feedback_decisions_rejected():
    row = VerifiedFeedback("owner", "task1", "incorrect_citation", digest(1), "user", "reviewer", True)
    with pytest.raises(ValueError, match="Conflicting feedback"):
        identify_opportunities((row, replace(row, accepted=False)))


def test_malformed_history_cohorts_rejected():
    row = {"dataset_checksum": digest(1), "config_digest": digest(2),
           "passed": True, "tokens": 50, "latency_ms": 100}
    with pytest.raises(ValueError):
        compare_history(({**row, "dataset_checksum": "invalid"},))
    with pytest.raises(ValueError):
        compare_history(({"passed": True},))
