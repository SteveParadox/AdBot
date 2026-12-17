"""Synthetic grading checks. No request leaves the test process."""

import hashlib
from pathlib import Path
import runpy

from app.agent.directory import directory_result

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
    state = {
        "source_relevance": True, "collection_url": catalog, "pages": ["page"], "terminal": True, "totals": [1],
        "records": {url: {"id": "e-1", "name": "Example", "classification": "match", "step_id": 2,
                          "observed_url": catalog, "source_url": url, "observed_at": "2026-12-17",
                          "method": "visible_directory", "quote": excerpt, "classification_quote": excerpt}},
    }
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
