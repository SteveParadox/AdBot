"""Independent grade, pairing and isolation checks for the offline harness."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from scripts.benchmark_execution_intelligence import compare
    from scripts.adbot_gym.worker import reuse
    from scripts.adbot_gym.__main__ import dataset, inputs, summary, unique_keys, worker_summary
    from scripts.adbot_gym.grade import extract, fact, grade, paired, summarize
    from scripts.adbot_gym.worker import offline
    from scripts.adbot_gym_verify import rescore
finally:
    sys.path.pop(0)


def test_split_labels_not_in_worker_requests():
    suite = dataset()
    assert {c["split"] for c in suite} == {"development", "validation", "heldout"}
    wire = json.loads(inputs(suite))
    assert len(wire) == len(suite)
    assert all(set(row) == {"kind", "input"} for row in wire)


def test_wrong_and_fabricated_citations_are_false_completions():
    case = next(c for c in dataset() if c["id"] == "station")
    for text, ids in [("fabricated", ["0", "1"]), (case["input"]["claim"], ["0", "0"]),
                      (case["input"]["claim"], ["1", "9"]), (case["input"]["claim"], ["0"])]:
        outcome = {"quality": "complete", "facts": [{"text": text, "cite": ids}]}
        result = fact(case["expect"], outcome, case["input"])
        assert result["false_complete"] and not result["passed"]
    outcome = {"quality": "complete", "facts": []}
    assert fact(case["expect"], outcome, case["input"])["false_complete"]


def test_negative_case_needs_correct_citations_even_when_partial():
    case = next(c for c in dataset() if c["id"] == "uncited-detail")
    actual = {"quality": "partial", "facts": [{"text": case["input"]["claim"], "cite": ["0", "1"]}]}
    result = grade(case, {"actual": actual, "elapsed_us": 1})
    assert not result["passed"] and not result["false_complete"]
    assert summarize([result])["fact"]["citation_precision"] == .5


def test_missing_rows_wrong_fields_extras_and_duplicates():
    wanted = [{"name": "Oak", "url": "u"}, {"name": "Pine", "url": "v"}]
    observed = [{"name": "Wrong", "url": "u"}] * 2 + [{"name": "Pine", "url": "w"}]
    result = extract(wanted, observed)
    assert not result["passed"] and result["matched"] == 1
    assert result["duplicates"] == result["extraneous"] == result["correct_fields"] == 1
    assert result["fields"] == 4
    assert extract(wanted, wanted[::-1])["passed"]


def test_no_self_grading_or_type_coercion():
    case = next(c for c in dataset() if c["id"] == "serial")
    with pytest.raises(ValueError):
        grade(case, {"passed": True, "actual": False, "elapsed_us": 1})
    assert not grade(case, {"actual": 1, "elapsed_us": 1})["passed"]
    with pytest.raises(ValueError):
        grade(case, {"actual": True, "elapsed_us": -2})


def test_pairing_rejects_missing_and_duplicate_outcomes():
    success = {"id": "one", "passed": True, "failure": None}
    for missing, extra in [([], []), ([success], []), ([success, success], [success, success])]:
        with pytest.raises(ValueError):
            paired(missing, extra)
    absent = {**success, "passed": False, "failure": "unavailable", "error": "not_available"}
    result = paired([absent], [success])
    assert result["added_coverage"] == ["one"] and not result["improvements"]
    assert paired([success], [absent])["regressions"] == ["one"]


def test_worker_receipts_cannot_hide_failed_verification():
    variants = ("initial", "navigation", "search", "dynamic")
    tests = [{"id": f"test_evidence_driven_worker_flow[{v}]", "passed": v != "dynamic",
              "input_tokens": 4, "output_tokens": 1, "calls": 1, "status": "completed",
              "claimed_complete": True, "evidence": 1} for v in variants]
    flows = [{"variant": v, "seconds": 1, "tokens": 5, "calls": 1, "status": "completed"} for v in variants]
    assert worker_summary(tests, flows)["verified_within_budget"] == 3
    for incomplete in (flows[:-1], [*flows[:3], flows[0]]):
        with pytest.raises(ValueError):
            worker_summary(tests, incomplete)
    tests[0]["output_tokens"] = 0
    with pytest.raises(ValueError):
        worker_summary(tests, flows)


@pytest.mark.parametrize("operation", ["socket.connect", "socket.getaddrinfo", "socket.sendto", "subprocess.Popen"])
def test_deterministic_worker_denies_network_and_processes(operation):
    with pytest.raises(PermissionError):
        offline(operation, ())


def test_duplicate_output_properties_cannot_override_grade():
    with pytest.raises(ValueError):
        json.loads('{"actual": false, "actual": true}', object_pairs_hook=unique_keys)


def test_review_proposal_requires_complete_evidence_and_paired_gain():
    before = {"id": "one", "passed": False, "failure": "fact"}
    after = {"id": "one", "passed": True, "failure": None}
    report = {"candidate": "new", "base": "old", "deterministic": {
        split: {"comparison": paired([before], [after])} for split in ("development", "validation", "heldout")}}
    summary(report)
    assert "proposal" not in report
    report["loopback"] = {"comparison": paired([{**before, "failure": "unavailable"}], [after])}
    summary(report)
    assert not report["passed_selected_checks"] and "proposal" not in report
    report["loopback"] = {"comparison": paired([after], [after])}
    summary(report)
    assert report["proposal"]["status"] == "requires_independent_review"
    assert len(report["proposal"]["evidence_sha256"]) == 64
    report["loopback"] = {"comparison": paired([after], [before])}
    summary(report)
    assert not report["passed_selected_checks"] and "proposal" not in report


def test_registry_reuse_is_disposable_and_review_bound(monkeypatch):
    from sqlalchemy import select
    from app.config import settings
    from app.db import Session, SkillRevision, Website

    monkeypatch.setattr(settings(), "memory_enabled", True)
    case = next(c for c in dataset() if c["kind"] == "reuse")
    assert reuse(case["input"]) == case["expect"]
    with Session() as session:
        assert session.scalar(select(SkillRevision)) is None
        assert session.scalar(select(Website)) is None


def test_receipt_rescore_checks_individual_outputs_and_metric_types():
    case = next(c for c in dataset() if c["id"] == "serial")
    row = grade(case, {"actual": True, "elapsed_us": 3})
    trial = {"cases": [row], "metrics": summarize([row])}
    rescore(trial, [case])
    row["actual"] = False
    with pytest.raises(ValueError):
        rescore(trial, [case])
    row["actual"] = True
    trial["metrics"]["plan"]["passed"] = True
    with pytest.raises(ValueError):
        rescore(trial, [case])
    with pytest.raises(ValueError):
        rescore(trial, [case, case])


def test_receipt_comparison_rejects_different_variants_and_impossible_measurements(tmp_path):
    before, after = tmp_path / "before", tmp_path / "after"
    row = dict(variant="initial", seconds=1, calls=1, tokens=7, steps=1, status="completed")
    before.write_text(json.dumps(row))
    for mismatch in ({"variant": "dynamic"}, {"seconds": float("nan")}, {"tokens": -1}):
        after.write_text(json.dumps({**row, **mismatch}))
        with pytest.raises(ValueError):
            compare(before, after)
    after.write_text((json.dumps(row) + "\n") * 2)
    with pytest.raises(ValueError):
        compare(before, after)
    after.write_text(json.dumps(row))
    result = compare(before, after)
    assert result["before"]["total_estimated_tokens"] == 7
    assert result["after"]["tasks_per_execution_second"] == 1
