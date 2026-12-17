"""Forgery controls exercise the same ingestion path as real measurements."""

from copy import deepcopy

import pytest

from scripts.adbot_gym4 import frozen, runner, sandbox


@pytest.fixture
def unavailable_worker():
    cases = frozen.load("development")
    env = {"python": "3.12.3", "chromium": "141.0.7390.37", "peak_parent_kib": 120000, "cpu_seconds": 2.1}
    supervisor = {"peak_sampled_rss_kib": 800000, "peak_sampled_threads": 80, "wall_seconds": 3.3, "cpu_affinity": 2}
    rows = [{"error": "unavailable", "metrics": {}, "elapsed_us": 40} for _ in runner.schedule(cases, 1)]
    return {"worker": {"environment": env, "rows": rows}, "supervisor": supervisor}


@pytest.fixture
def unavailable_report(unavailable_worker):
    trial = runner.graded(frozen.load("development"), 1, unavailable_worker)
    trial.update(container_seconds=5)
    return {
        "manifest": frozen.MANIFEST,
        "split": "development",
        "grader": runner.code_digest(runner.GRADER),
        "build": {
            "revision": frozen.manifest()["baseline"],
            "app_tree": "ab7203a8bccffd585c1fdfb50b77fca8cfaad29d",
            "image": sandbox.IMAGE,
            "asset": None,
            "libraries": "a" * 64,
            "limits": sandbox.LIMITS,
            "worker": runner.code_digest(sandbox.WORKER),
        },
        "trials": [trial],
        "started": runner.now(),
        "finished": runner.now(),
    }


def test_no_credit_for_unavailable_probes(unavailable_report):
    metrics = unavailable_report["trials"][0]["metrics"]
    assert metrics["primary"]["pass"]["rate"] == 0
    assert metrics["primary"]["pass"]["total"] == 115
    assert metrics["all_attempts"] == 125
    assert metrics["semantics"]["macro_f1"] == 0
    assert metrics["research"]["citation_precision"]["total"] == 0
    assert metrics["extraction"]["field_accuracy"]["rate"] is None
    assert metrics["extraction"]["coverage"]["rate"] == 0
    assert metrics["recovery"]["pass"]["rate"] == 0
    assert metrics["decision_boundaries"]["catalog"]["supported_positive_completion"]["rate"] == 0


@pytest.mark.parametrize("op", ["drop", "add", "score", "wall", "rss", "threads", "cpu"])
def test_untrusted_envelope_rejected(op, unavailable_worker):
    cases = frozen.load("development")
    data = unavailable_worker["worker"]["rows"]
    monitor = unavailable_worker["supervisor"]
    match op:
        case "drop":
            data.pop()
        case "add":
            data.append(data[0])
        case "score":
            data[0]["passed"] = True
        case "wall":
            monitor["wall_seconds"] = -3
        case "rss":
            monitor["peak_sampled_rss_kib"] = 4_000_000
        case "threads":
            monitor["peak_sampled_threads"] = 300
        case "cpu":
            monitor["cpu_affinity"] = 8
    with pytest.raises(ValueError):
        runner.graded(cases, 1, unavailable_worker)


@pytest.mark.parametrize("op", ["pass", "identity", "arm", "worker", "image", "summary", "grader", "manifest"])
def test_artifact_forgery_rejected(tmp_path, unavailable_report, op, monkeypatch):
    # A shallow evaluation checkout may not retain this historical commit.
    monkeypatch.setattr(sandbox, "git", lambda *args: b"ab7203a8bccffd585c1fdfb50b77fca8cfaad29d\n")
    original = tmp_path / "original.json"
    fingerprint = runner.save(original, unavailable_report)
    assert runner.replay(original)[1] == fingerprint
    with pytest.raises(FileExistsError):
        runner.save(original, {})
    report = deepcopy(unavailable_report)
    trial = report["trials"][0]
    row = trial["rows"][0]
    match op:
        case "pass":
            row["passed"] = True
        case "identity":
            row["id"] = trial["rows"][1]["id"]
        case "arm":
            row["mode"] = "unexpected"
        case "worker":
            report["build"]["worker"] = "0" * 64
        case "image":
            report["build"]["image"] = "latest"
        case "summary":
            trial["metrics"]["primary"]["pass"]["rate"] = 1.0
        case "grader":
            report["grader"] = "0" * 64
        case "manifest":
            report["manifest"] = "0" * 64
    altered = tmp_path / "altered.json"
    runner.save(altered, report)
    with pytest.raises(ValueError):
        runner.replay(altered)
