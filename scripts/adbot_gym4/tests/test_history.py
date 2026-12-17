import pytest

from scripts.adbot_gym4 import history


def test_trial_repetitions_are_not_independent_tasks():
    baseline = [{"id": "one", "mode": "primary", "passed": True}, {"id": "two", "mode": "primary", "passed": True}]
    candidate = [{**baseline[0], "passed": False}, baseline[1], {"id": "one", "mode": "parallel", "passed": True}]
    report = history.repeatability([{"rows": baseline}, {"rows": candidate}])
    assert report["primary_attempts"] == 4
    assert report["all_trials_pass"]["total"] == 2
    assert report["all_trials_pass"]["successes"] == 1
    assert report["inconsistent_ids"] == ["one"]
    assert history.repeatability([{"rows": baseline}])["inconsistent_ids"] is None


def test_prompt_change_fingerprint_does_not_claim_strategy_change(monkeypatch):
    def files(*args):
        revision = args[3]
        return b"100644 blob " + revision.encode() + b"\tbackend/app/agent/model_context.py\0"

    monkeypatch.setattr(history.sandbox, "git", files)
    a = history.fingerprints("a" * 40)
    b = history.fingerprints("b" * 40)
    assert a["planning"] == b["planning"]
    assert a["prompt_context"] != b["prompt_context"]


def test_history_refuses_duplicate_receipts(monkeypatch):
    fake = {
        "split": "development",
        "build": {"revision": "f" * 40, "app_tree": "0" * 40, "libraries": "1" * 64, "asset": None},
        "started": "2026-01-02",
        "trials": [],
    }
    monkeypatch.setattr(history.runner, "replay", lambda *args: (fake, "aa"))
    monkeypatch.setattr(history, "fingerprints", lambda rev: {})
    with pytest.raises(ValueError, match="duplicate"):
        history.history(["first", "copy"])


def test_history_refuses_mixed_splits(monkeypatch):
    def fake(split, *args):
        return (
            {
                "split": split,
                "build": {"revision": "f" * 40, "app_tree": "0" * 40, "libraries": "1" * 64, "asset": None},
                "started": "2026-01-02",
                "trials": [],
            },
            split,
        )

    monkeypatch.setattr(history.runner, "replay", fake)
    monkeypatch.setattr(history, "fingerprints", lambda rev: {})
    with pytest.raises(ValueError, match="equal splits"):
        history.history(["development", "validation"])
