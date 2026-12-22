"""Public telemetry projections use synthetic measurements only."""

import json
from pathlib import Path

import pytest

from scripts.adbot_gym4 import horizon_publication as publication

PRIVATE = "Private observation omitted from all tables"


def record(index, family, *, primary=True, positive=True, admitted=True, passed=True):
    return {
        "id": PRIVATE + str(index),
        "family": family,
        "positive": positive,
        "primary": primary,
        "provider": "off",
        "status": "completed" if admitted else None,
        "signal": admitted,
        "unavailable": None if admitted else "admission_503",
        "false_success": admitted and not passed,
        "passed": admitted and passed,
        "answer": admitted and passed,
        "issues": [PRIVATE],
        "extra": PRIVATE,
        "scope_violations": {PRIVATE: 0},
        "counts": {},
        "usage": {},
        "mechanism": {"extra": PRIVATE},
    }


def test_release_contains_only_measures_and_provenance():
    rows = []
    for family in range(1, 13):
        for positive in (True, False):
            rows.append(record(len(rows), family, positive=positive, passed=positive))
            if family in (11, 12):
                rows.append(record(len(rows), family, positive=positive, primary=False, passed=positive))
    card = {
        "rows": rows,
        "scores": {"all_job_resources": {}},
        "seal": "one",
        "manifest": "two",
        "build": dict(
            revision="a", app_tree="b", image="c", libraries="d", asset=None, limits={}, worker="e", unrelated=PRIVATE
        ),
    }
    published = publication.arm(card)
    assert PRIVATE not in json.dumps(published)
    assert published["primary"]["attempts"] == 24
    assert published["primary"]["false_per_signal"]["successes"] == 12
    assert published["controls"]["attempts"] == 4
    assert published["prerequisites"]["attempts"] == 0
    assert len(published["family_pairs"]) == 12


def test_shared_admissions_are_a_secondary_comparison():
    left = [record(1, 1, admitted=False), record(2, 2)]
    right = [record(1, 1), record(2, 2, passed=False)]
    comparison = publication.matched(left, right)
    assert comparison["attempts"] == 2
    assert comparison["both_admitted"] == 1
    assert comparison["all_pairs"] == {"gained": 1, "lost": 1}
    assert comparison["common_transitions"] == {"lost": 1}
    assert publication.cohort(left)["all_gates"]["total"] == 2
    with pytest.raises(ValueError):
        publication.matched(left, right[::-1])


def test_invalid_seal_stops_before_private_replay(tmp_path: Path, monkeypatch):
    (tmp_path / "sealed.json").write_bytes(b"{}\n")
    monkeypatch.setattr(publication.trial, "compare", lambda *args: pytest.fail("Unexpected private replay"))
    with pytest.raises(ValueError, match="Unrecognized external"):
        publication.publish(tmp_path, tmp_path, tmp_path, ["invalid", "invalid"])


def test_retention_is_reported_separately_from_completion():
    item = record(1, 8, passed=False)
    item["recovery"] = dict(interrupted=True, resumed=True, branches=True, provider_schedule=False)
    result = publication.cohort([item], full=True)
    assert result["observed_recovery_events"]["resumed"] == 1
    assert result["observed_recovery_events"]["provider_schedule"] == 0
    assert result["recovery_scheduled"]["successes"] == 0
