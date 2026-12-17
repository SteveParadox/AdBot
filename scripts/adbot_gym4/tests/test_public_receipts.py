"""Recheck committed scores in shallow checkouts. Full replay also checks the application Git object."""

from pathlib import Path

import pytest

from scripts.adbot_gym4 import audit, frozen, grade, jobs, reviews, runner, sandbox

D = Path(__file__).resolve().parents[3] / "docs/intelligence/stage4/evaluation-results"
TRIALS = [
    "main-development",
    "main-validation",
    "original40-development",
    "original40-validation",
    "patch40-e708812-development",
    "patch40-e708812-noasset-development",
]


@pytest.mark.parametrize("stem", TRIALS)
def test_committed_component_scores(stem):
    raw = (D / f"{stem}.json").read_bytes()
    report = frozen.parse(raw)
    assert report["grader"] == runner.code_digest(runner.GRADER)
    assert report["build"]["worker"] == runner.code_digest(sandbox.WORKER)
    assert report["manifest"] == frozen.MANIFEST
    assert report["split"] in {"development", "validation"}
    cases = frozen.load(report["split"])
    lookup = {c.id: c for c in cases}
    postflight = []
    for trial, item in enumerate(report["trials"], 1):
        rows = [{k: v for k, v in r.items() if k not in {"passed", "mode", "id"}} for r in item["rows"]]
        reply = {"supervisor": item["supervisor"], "worker": {"environment": item["environment"], "rows": rows}}
        score = runner.graded(cases, trial, reply)
        score.update(container_seconds=item["container_seconds"])
        assert grade.exact(score, item)
        for r in item["rows"]:
            if lookup[r["id"]].task not in {"membership", "matrix"}:
                continue
            for actual in r.get("actual", []):
                if actual["evidence"] is None:
                    assert actual["prediction"] == "unknown"
                else:
                    assert type(actual["evidence"]) is str
        postflight.append(audit.inspect(cases, item))
    assert postflight and all(v["semantic_measurement_usable"] for v in postflight)
    assert grade.exact(
        frozen.parse((D / f"{stem}.audit.json").read_bytes()),
        {"artifact_sha256": frozen.digest(raw), "audit_sha256": runner.code_digest(["audit.py"]), "trials": postflight},
    )


@pytest.mark.parametrize(
    "stem", ["main-development", "main-validation", "original40-development", "e708812-development"]
)
def test_committed_job_scores(stem):
    data = frozen.parse((D / f"job-{stem}.json").read_bytes())
    assert data["manifest"] == frozen.MANIFEST and data["profile"] == "whole_job_v1"
    assert data["build"]["worker"] == jobs.worker_hash() and data["grader"] == jobs.score_hash()
    result = data["result"]
    reply = {
        "worker": {"cpu_seconds": result["cpu_seconds"], "rows": [r["receipt"] for r in result["rows"]]},
        "supervisor": result["supervisor"],
    }
    assert grade.exact(result, jobs.summarize(jobs.catalog(data["split"]), reply))


def test_committed_specialist_scores():
    receipts = list(D.glob("review-*.json"))
    assert receipts
    for path in receipts:
        data = frozen.parse(path.read_bytes())
        assert all(data[k] == value for k, value in reviews.provenance().items())
        assert data["build"]["worker"] == data["worker"]
        assert grade.exact(reviews.grade_response(data["raw"], data["parallel"]), data["score"])


def specialist_arms(tag="265e6eb"):
    return [frozen.parse((D / f"review-{tag}-{arm}.json").read_bytes()) for arm in ("inline", "parallel")]


@pytest.mark.parametrize("tag", ["265e6eb", "b6da46c", "93ade90"])
def test_specialist_comparison_matches_only_equivalent_transitions(tag):
    from scripts.adbot_gym4 import review_comparison

    inline, parallel = specialist_arms(tag)
    report = frozen.parse((D / f"specialist-comparison-{tag}.json").read_bytes())
    assert report["code"] == runner.code_digest(["review_comparison.py", "reviews.py"])
    assert report["receipts"] == [frozen.digest(frozen.canonical(x) + b"\n") for x in (inline, parallel)]
    expected = review_comparison.compare(inline, parallel)
    assert all(grade.exact(report[k], v) for k, v in expected.items())
    assert len(expected["additional_delegated"]) == 2
    assert all(v["scheduled_rejection"]["n"] == 5 for v in expected["matched"].values())
    assert all(v["scheduled_verification"]["n"] == 19 for v in expected["matched"].values())


def test_comparison_refuses_different_builds_or_missing_faults():
    from scripts.adbot_gym4 import review_comparison

    inline, parallel = specialist_arms()
    with pytest.raises(ValueError):
        review_comparison.compare(inline, inline)
    with pytest.raises(ValueError):
        review_comparison.compare(inline, parallel | {"build": {}})
    parallel["score"]["transitions"][0]["fault"] = "other"
    with pytest.raises(ValueError):
        review_comparison.compare(inline, parallel)


def test_missing_timings_and_changed_verdicts_remain_visible():
    from scripts.adbot_gym4 import review_comparison

    inline, parallel = specialist_arms()
    parallel["raw"]["worker"]["attempts"][0][1] = {"error": "unavailable"}
    parallel["score"] = reviews.grade_response(parallel["raw"], True)
    updated = review_comparison.compare(inline, parallel)
    assert updated["changed_dispositions"] == [["restart", 1]]
    assert updated["changed_passes"] == [{"fault": "restart", "benefits": "inline"}]
    assert updated["matched"]["parallel"]["missing_timings"] == [["restart", 1]]
    assert updated["matched"]["parallel"]["counts"]["blocked_controls"] == 5


def test_restoration_diagnostics_regrade_preserves_rejected_baselines():
    from scripts.adbot_gym4 import publication

    paths = list(D.glob("restored-*.json"))
    assert paths
    for path in paths:
        data = frozen.parse(path.read_bytes())
        assert all(data[k] == v for k, v in publication.fingerprints().items())
        assert data["build"]["worker"] == data["worker"]
        assert grade.exact(data["score"], publication.score(data["reply"]["worker"]))
