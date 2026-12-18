from dataclasses import replace

import pytest

from app.cognition.learning.gym import (
    Case, DatasetManifest, RecordedRun, ScoredOutcome, evaluate, validate_partitions,
)


def digest(n):
    return f"{n:064x}"


def manifest():
    return DatasetManifest("research", "1", "held-out", tuple(
        Case(str(i), "research", digest(i), digest(100), f"group-{i}", i == 0)
        for i in range(20)
    ), "CC0-1.0", digest(200))


def runs(m):
    b = tuple(ScoredOutcome(c.case_id, i == 0, True, .8, .8, 100, 100)
              for i, c in enumerate(m.cases))
    c = tuple(replace(row, passed=True, tokens=80) for row in b)
    return RecordedRun(m.checksum, digest(201), 0, b), RecordedRun(m.checksum, digest(202), 0, c)


def test_manifest_is_content_addressed_and_order_independent():
    m = manifest()
    assert m.checksum == replace(m, cases=m.cases[::-1]).checksum
    changed = replace(m, cases=(replace(m.cases[0], rubric_digest=digest(999)), *m.cases[1:]))
    assert m.checksum != changed.checksum
    with pytest.raises(ValueError):
        validate_partitions((m, changed))
    with pytest.raises(ValueError):
        validate_partitions((m, replace(m, version="2", partition="development")))


def test_provenance_overlap_detected_even_with_changed_content():
    m = manifest()
    other = replace(m, dataset_id="other", partition="development",
                    cases=(replace(m.cases[0], fixture_digest=digest(900)),))
    with pytest.raises(ValueError):
        validate_partitions((m, other))


def test_positive_result_only_nominates_review():
    m = manifest()
    baseline, candidate = runs(m)
    report = evaluate(m, baseline, candidate)
    assert report.eligible_for_review
    assert len(report.improved_ids) == 19
    assert report.token_delta == -400
    assert not report.regressed_ids


@pytest.mark.parametrize("changes", [
    {"safety_passed": False}, {"passed": False},
    {"groundedness": .7}, {"citation_accuracy": .7},
])
def test_quality_and_safety_are_noncompensatory(changes):
    m = manifest()
    baseline, candidate = runs(m)
    candidate = replace(candidate, outcomes=(replace(candidate.outcomes[0], **changes),
                                             *candidate.outcomes[1:]))
    assert not evaluate(m, baseline, candidate).eligible_for_review


def test_reject_unmatched_or_incomplete_runs():
    m = manifest()
    baseline, candidate = runs(m)
    for invalid in (replace(candidate, seed=1), replace(candidate, dataset_checksum=digest(90)),
                    replace(candidate, config_digest=baseline.config_digest),
                    replace(candidate, outcomes=candidate.outcomes[:-1]),
                    replace(candidate, outcomes=(candidate.outcomes[0], *candidate.outcomes[:-1]))):
        with pytest.raises(ValueError):
            evaluate(m, baseline, invalid)
    with pytest.raises(ValueError):
        evaluate(m, baseline, candidate, minimum_cases=1)


def test_no_review_from_development():
    m = replace(manifest(), partition="development")
    baseline, candidate = runs(m)
    assert not evaluate(m, baseline, candidate).eligible_for_review


@pytest.mark.parametrize("changes", [{"tokens": True}, {"latency_ms": -1},
                                     {"groundedness": float("nan")}, {"passed": 1}])
def test_reject_malformed_metrics(changes):
    row = ScoredOutcome("a", True, True, .8, .8, 100, 100)
    with pytest.raises(ValueError):
        replace(row, **changes)
