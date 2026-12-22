"""Verify the publication boundary on existing public fixtures without opening private files."""

from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.adbot_gym4 import aggregate_pair as report
from scripts.adbot_gym4 import frozen, grade

PUBLIC = Path(__file__).resolve().parents[3] / "docs/intelligence/stage4/evaluation-results"


def read(stem):
    return frozen.parse((PUBLIC / f"{stem}.json").read_bytes())


@pytest.mark.parametrize(
    "field,changed",
    [
        ("split", "development"),
        ("manifest", "changed"),
        ("grader", "x"),
        ("worker", "x"),
        ("audit", "x"),
        ("trials_per_revision", 2),
        ("asset", {"foo": "bar"}),
        ("primary", 2),
        ("library_lock", "changed"),
        ("order", ["candidate", "baseline"]),
        ("image", "other"),
    ],
)
def test_original_pair_contract_is_mandatory(field, changed):
    lock = read("follow50-heldout-lock")
    report.validate_lock(lock)
    lock[field] = changed
    with pytest.raises(ValueError):
        report.validate_lock(lock)


def test_aggregate_outputs_never_include_row_data_or_control_ids():
    trial = read("main-development")["trials"][0]
    controls = trial["metrics"]["ablations"]["paired_modes"]
    for alteration in controls.values():
        alteration.update(gained=["opaque-id"], lost=["other-id"])
    for row in trial["rows"]:
        row.update(actual="arbitrary candidate output", id="secret-id")
    out = report.summarize(trial)
    raw = frozen.canonical(out)
    assert not any(v in raw for v in (b"secret-id", b"opaque-id", b"other-id", b"arbitrary candidate output"))
    assert all(item["gained"] == item["lost"] == 1 for item in out["controls"].values())
    assert out["primary"]["pass"] == trial["metrics"]["primary"]["pass"]
    assert "matrix" not in out["semantic_classification"]


@pytest.mark.parametrize(
    "data",
    [
        {"id": 1},
        {"bad Name": 2},
        {"f" * 18: True},
        {"input": 1},
        {"rows": [1, 0]},
        {"case": "not a statistic"},
        {"sample": [{"user": "untrusted"}]},
        {"sample": [1, 2, 3]},
    ],
)
def test_projection_fails_closed_on_private_shapes(data):
    with pytest.raises(ValueError):
        report.rates_only(data)


def test_counts_are_matched_on_primary_ids_and_reconcile_with_archived_comparison():
    baseline = read("main-development")["trials"][0]
    candidate = read("original40-development")["trials"][0]
    paired = read("main-v-original40-development")["trials"][0]["all"]
    candidate["rows"].reverse()
    counts = report.domains(frozen.load("development"), baseline, candidate)
    assert sum(v["total"] for v in counts.values()) == paired["left"]["pass"]["total"] == 115
    for metric in ("lost", "gained"):
        assert sum(v[metric] for v in counts.values()) == len(paired[metric])
    assert sum(v["candidate"] for v in counts.values()) == paired["right"]["pass"]["successes"]


def test_unpublished_domain_names_stay_private():
    counts = {
        "named_private_question": Counter(total=2, baseline=0, candidate=2, gained=2),
        "other_private_question": Counter(total=3, baseline=1, candidate=0, lost=1),
    }
    out = report.public_domains(counts)
    assert set(out) == {"other"}
    assert out["other"]["gained"] == 2 and out["other"]["lost"] == 1
    assert out["other"]["baseline"]["total"] == 5


def test_interval_uses_task_weighted_paired_domain_resampling():
    config = read("follow50-heldout-lock")["interval"]
    data = {"first": Counter(total=9, candidate=9, baseline=0), "second": Counter(total=1, candidate=0, baseline=1)}
    out = report.interval(data, config)
    assert out["difference"] == 0.8 and out["bootstrap95"] == [-1, 1]
    assert grade.exact(out, report.interval(dict(reversed(list(data.items()))), config))
    assert report.interval({"first": Counter(total=9, candidate=9, baseline=9)}, config)["bootstrap95"] == [0.0, 0.0]


def test_arm_requires_the_approved_build_and_complete_counts():
    original = read("main-development")
    cases = frozen.load("development")
    lock = read("follow50-heldout-lock")
    lock.update(
        split="development", primary=len(cases), attempts_per_trial=original["trials"][0]["metrics"]["all_attempts"]
    )
    lock["applications"]["baseline"] = {k: original["build"][k] for k in ("revision", "app_tree")}
    assert report.validate_arm(lock, "baseline", original, cases) == original["trials"][0]
    for change in ("libraries", "asset", "revision", "image", "worker", "limits"):
        other = deepcopy(original)
        other["build"][change] = "changed"
        with pytest.raises(ValueError):
            report.validate_arm(lock, "baseline", other, cases)
    with pytest.raises(ValueError):
        report.validate_arm(lock, "baseline", original, cases[:-1])


def test_heldout_release_binds_the_frozen_contract_and_contains_aggregates_only():
    import re

    lock = read("follow50-heldout-lock")
    data = read("follow50-heldout")
    report.validate_lock(lock)
    assert data["format"] == "gym4-pair-aggregates-v1"
    assert data["lock_sha256"] == frozen.digest((PUBLIC / "follow50-heldout-lock.json").read_bytes())
    assert data["reporter_sha256"] == report.runner.code_digest(["aggregate_pair.py"])
    assert set(data["receipt_sha256"]) == {"baseline", "candidate"}
    assert len(set(data["receipt_sha256"].values())) == 2
    assert all(re.fullmatch("[0-9a-f]{64}", x) for x in data["receipt_sha256"].values())
    assert set(data["runtime_versions"]) == {"python", "chromium"}
    assert all(re.fullmatch("[0-9.]{3,25}", x) for x in data["runtime_versions"].values())
    for arm in ("baseline", "candidate"):
        stats = report.rates_only(data[arm])
        assert stats["attempts"] == lock["attempts_per_trial"] == 327
        assert stats["primary"]["pass"]["total"] == lock["primary"] == 300
        assert stats["primary"] == data["paired"]["all"][arm]
        for key in ("total", "successes"):
            total = sum(group[arm][key] for group in data["domains"].values())
            assert total == stats["primary"]["pass"][key]
    assert set(data) == {
        "format",
        "lock_sha256",
        "receipt_sha256",
        "reporter_sha256",
        "runtime_versions",
        "baseline",
        "candidate",
        "paired",
        "domains",
        "paired_difference",
    }
    report.rates_only(data["domains"])
    pair = report.rates_only(data["paired"])["all"]
    for key in ("gained", "lost"):
        assert pair[key] == sum(group[key] for group in data["domains"].values())
    delta = pair["candidate"]["pass"]["successes"] - pair["baseline"]["pass"]["successes"]
    assert delta == pair["gained"] - pair["lost"]
    assert pair["changed_response"] >= pair["gained"] + pair["lost"]
    assert data["paired_difference"]["difference"] == round(delta / lock["primary"], 6)
    assert set(data["paired_difference"]) == {"domains", "bootstrap95", "difference"}
    assert all(type(v) in (float, int) and -1 <= v <= 1 for v in data["paired_difference"]["bootstrap95"])


def test_release_public_hashes_and_cluster_interval_are_reproducible_without_private_keys():
    document = (PUBLIC.parent / "evaluation-follow50.md").read_text()
    for stem in ("follow50-heldout-lock", "follow50-heldout"):
        fingerprint = frozen.digest((PUBLIC / f"{stem}.json").read_bytes())
        assert f"`{fingerprint}`" in document
    data = read("follow50-heldout")
    lock = read("follow50-heldout-lock")
    counts = {}
    for domain, scores in data["domains"].items():
        n = scores["baseline"]["total"]
        assert n == scores["candidate"]["total"]
        counts[domain] = {"total": n}
        for arm in ("baseline", "candidate"):
            passed = scores[arm]["successes"]
            counts[domain][arm] = passed
            assert grade.exact(report.metrics.proportion(passed, n), scores[arm])
        assert counts[domain]["candidate"] - counts[domain]["baseline"] == scores["gained"] - scores["lost"]
    assert report.interval(counts, lock["interval"]) == data["paired_difference"]
