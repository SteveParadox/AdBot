"""Restore failed acquisitions and actual denials in the offline scorecard."""
from pathlib import Path
import runpy

import pytest


reducer = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/summarize_stage4_recovery.py"))
grade = reducer["validate"]
stats = reducer["stats"]
base = dict(subject="First", field="Number", cohort=0, case="fresh", allowance=2, phase="approved",
            policy="worker", memory=True, steps=2, actions=["OBSERVE", "COMPLETE"],
            calls=["synthesize", "verify"], admitted=2, input_estimate=130, output_estimate=30,
            input_bytes=520, terminal="completed", verified=True, false_success=False, supported=True,
            origins=["reviewed_render_skill", "evidence_acquisition"], reads=2, loads=1,
            unauthorized=0, elapsed_ms=210, cpu_ms=57, activation="active")


def test_unavailable_acquisition_stays_in_policy_denominator():
    missed = dict(base, subject="Second", activation="unavailable", actions=[None], steps=1, origins=[None],
                  terminal="failed", verified=False, supported=False, calls=[], admitted=0, reads=1, elapsed_ms=10)
    rows = [base, missed]
    grade(rows)
    score = stats(rows)
    assert score["verified"] == score["dispatches"] == score["unavailable_review"] == 1
    assert score["attempts"] == score["distinct_objectives"] == 2 and score["rate"] == .5
    assert score["median_ms"] == 110 and score["p95_ms"] == 210
    assert score["attempt_wilson_95"] == [.0945, .9055]
    with pytest.raises(ValueError, match="Duplicated"):
        grade([*rows, missed])


@pytest.mark.parametrize("mutation", [
    {"case": "bad_citation"}, {"case": "stalled"}, {"memory": False}, {"supported": False},
    {"activation": "unavailable"}, {"admitted": 1}, {"terminal": "skipped"}, {"allowance": 1},
    {"origins": ["reviewed_render_skill"] * 2}, {"calls": ["synthesize", "decide"]},
    {"token_cap": 120, "trigger": "tokens", "denials": ["decide"]},
    {"token_cap": 2500, "trigger": "tokens", "denials": ["verify"]},
])
def test_forged_grades_and_impossible_accounting_fail_closed(mutation):
    with pytest.raises(ValueError):
        grade([{**base, **mutation}])


def test_a_false_success_is_recorded_as_a_miss():
    false = dict(base, supported=False, verified=False, false_success=True, case="bad_citation")
    grade([false])
    record = stats([false])
    assert record["false_success"] == 1 and record["verified"] == 0
    assert record["admissions_per_verified"] is None

