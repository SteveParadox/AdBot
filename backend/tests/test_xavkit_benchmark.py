"""Synthetic grading checks. No request leaves the test process."""

import hashlib
from pathlib import Path
import runpy
from unittest.mock import Mock

from app.agent.classification import AssessmentBatch, apply_assessments, assessment_payload
from app.agent.directory import DirectoryCollection, directory_result
from app.agent.routing import directory_intent

benchmark = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/benchmark_xavkit.py"))
grade = benchmark["grade"]


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def sample():
    catalog = "https://example.org/catalog"
    url = catalog + "/example"
    reference = {
        "catalog": catalog, "sorted_url_sha256": digest(url), "page_sizes": [1],
        "expected": [{"title": "Example", "url": url, "support_words": 5,
                      "support_sha256": digest("example is an ai assistant")}],
    }
    excerpt = "Example is an AI assistant for conversation."
    state = {}
    # Supply a valid reviewed record through the production evidence contract.
    # The external reference and all grading checks remain independent.
    objective = benchmark["TASK"]["objective"]
    directory = DirectoryCollection(directory_intent(objective, {}), state, objective=objective)
    directory.advance({
        "url": catalog, "elements": [], "directory": {
            "kind": "tools", "filtered": False, "busy": False, "truncated": False, "total": 1,
            "rows": [{"name": "Example", "href": url, "quote": excerpt, "description": excerpt, "category": ""}],
        },
    }, 2, Mock(check=lambda value: value))
    row = state["records"][url]
    payload = assessment_payload(directory.entity, [row], objective=objective)
    proposal = AssessmentBatch(records=[{"id": 1, "classification": "match", "evidence": 1}])
    verdict = dict(row)
    assert apply_assessments([verdict], payload, proposal, review=proposal.model_copy(deep=True)) == 1
    directory.save_classification(row, verdict)
    return {"status": "completed", "memory": {"directory": state}, "result": directory_result(state)}, reference


def test_xavkit_requires_independent_catalog_and_grounded_claims():
    task, reference = sample()
    assert grade(task, reference)["verified"]
    task["result"]["evidence"][0]["classification_quote"] = "Example"
    report = grade(task, reference)
    assert report["false_success"] and report["citation_precision"] == 0


def test_xavkit_requires_review_when_catalog_may_have_changed():
    for changed in ("count", "urls"):
        task, reference = sample()
        if changed == "count":
            task["result"]["directory"]["advertised_total"] += 1
        else:
            reference["sorted_url_sha256"] = digest("same count but different catalog")
        report = grade(task, reference)
        assert report["requires_reference_review"] and not report["verified"]
        assert report["reported_complete"] and report["false_success"] is None
        assert report["match_coverage"] is report["citation_precision"] is None
    task, reference = sample()
    task["memory"]["directory"]["records"].clear()
    report = grade(task, reference)
    assert report["false_success"] and not report["requires_reference_review"]


def test_xavkit_rejects_duplicate_and_preserves_partial():
    task, reference = sample()
    task["result"]["claims"] *= 2
    report = grade(task, reference)
    assert report["false_success"] and report["duplicate_urls"] == 1
    task["status"] = "failed"
    task["result"]["partial"] = True
    task["result"]["verification"]["complete"] = False
    report = grade(task, reference)
    assert not report["verified"] and not report["false_success"]
    assert report["retained_rows"] == 1


def test_xavkit_requires_consistent_output_records():
    task, reference = sample()
    task["result"]["directory"]["records"] = []
    assert grade(task, reference)["false_success"]
