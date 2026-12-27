"""Host-only controls. No accepted studies or held-out labels needed."""

from copy import deepcopy
import json

import pytest

from scripts.adbot_gym4.adaptive.experience import experiment, outcomes


def test_bootstrap_is_task_weighted_when_a_pair_has_only_one_eligible_task():
    groups = {i: [0, 0] if i < 14 else [1] for i in range(16)}
    assert outcomes.paired(groups) == [0, 0.185185]


def test_support_binding_changes_on_scope_or_label_change():
    demo = {"objective": "scope", "job": "A", "configuration": "C"}
    base = [["sample"], ["d", "match", 2, ["r"]]]
    first = experiment.bind(demo, base)
    assert first[1][-1] != experiment.bind(dict(demo, objective="another"), base)[1][-1]
    assert first[1][-1] != experiment.bind(dict(demo, job="other"), base)[1][-1]
    changed = deepcopy(base)
    changed[1][1] = "nonmatch"
    assert first[1][-1] != experiment.bind(demo, changed)[1][-1]


@pytest.mark.parametrize(
    "tamper", ["fallback", "latency", "revision", "method", "balance", "training_time"]
)
def test_replay_rejects_a_modified_model_or_output(tamper):
    state = dict(method="direct", revision="b" * 64, elapsed=30)
    ranked = [[1, 2, 0], 20]
    direct = [1, 2, 0]
    outcomes.validate_state("nearest", state, ranked, direct, False)
    contrast = False
    if tamper == "fallback":
        ranked[0] = [0, 2, 1]
    if tamper == "latency":
        ranked[1] = -100
    if tamper == "revision":
        state["revision"] = "not-a-version"
    if tamper == "method":
        state["method"] = "linear"
    if tamper == "balance":
        contrast = True
    if tamper == "training_time":
        state["elapsed"] = True
    with pytest.raises(ValueError):
        outcomes.validate_state("nearest", state, ranked, direct, contrast)


def test_changed_measurements_or_application_identity_prevent_replay(tmp_path):
    meta = dict(
        revision="f" * 40,
        app_tree="e" * 40,
        reader=experiment.fingerprints()["reader.py"],
        isolation="development",
    )
    context = dict(metadata=meta, sources=experiment.fingerprints())
    (tmp_path / "source.json").write_text(json.dumps(context))
    (tmp_path / "0.json.gz").write_bytes(b"frozen")
    (tmp_path / "measurement.json").write_text(
        json.dumps(experiment.measurements(tmp_path))
    )
    outcomes.check_manifest(tmp_path, context, 1, local=True)
    with pytest.raises(ValueError):
        outcomes.check_manifest(tmp_path, context, 1, local=False)
    with pytest.raises(ValueError):
        outcomes.check_manifest(tmp_path, dict(context, metadata={}), 1, local=True)
    (tmp_path / "0.json.gz").write_bytes(b"regraded")
    with pytest.raises(ValueError):
        outcomes.check_manifest(tmp_path, context, 1, local=True)


def test_rank_none_found_counts_all_verified_effort():
    assert outcomes.rank_stats([0, 1], ["unknown", "nonmatch"], 0)["first"] is None
    with pytest.raises(ValueError):
        outcomes.rank_stats([1, 1], ["unknown", "nonmatch"], 0)
    with pytest.raises(ValueError):
        outcomes.rank_stats([False, True], ["match", "nonmatch"], 0)


def test_selection_is_conditioned_on_policy_and_observed_balance():
    assert experiment.mechanism("diversity", []) == "random"
    assert experiment.mechanism("uncertainty", ["match"]) == "diversity"
    assert experiment.mechanism("mixed", ["match", "nonmatch"]) == "positive"
    assert experiment.mechanism("random", ["match", "nonmatch"]) == "random"


def test_verify_actor_before_projecting_observations():
    task = dict(id="1", objective="new")
    with pytest.raises(ValueError):
        experiment.acquire(None, task, {}, {"objective": "old"}, 11, "random", 10)


@pytest.mark.parametrize(
    "tamper",
    ["rank", "reason", "brier", "concordance", "fit", "audit", "absence", "range"],
)
def test_monotone_calibration_cannot_reverse_a_ranking_or_invent_a_contrast(tamper):
    ranking = [1, 0, 2]
    checked = dict(
        reason="ranking_only",
        method="linear",
        revision="a" * 64,
        calibrated_revision="a" * 64,
        elapsed=25,
        calibration=True,
        concordance=0.91,
        brier=0.15,
    )
    direct = [1, 2, 0]

    def evaluate():
        outcomes.validate_state(
            "monitored",
            checked,
            (ranking, 10),
            direct,
            True,
            linear=[1, 0, 2],
            contrasted=True,
        )

    evaluate()
    if tamper == "rank":
        ranking.reverse()
    if tamper == "reason":
        checked["reason"] = "unmeasured"
    if tamper == "brier":
        checked["brier"] = -17
    if tamper == "concordance":
        checked["concordance"] = 0.0
    if tamper == "fit":
        checked["revision"] = "c" * 64
    if tamper == "audit":
        checked.pop("calibrated_revision")
    if tamper == "absence":
        checked["concordance"] = None
    if tamper == "range":
        checked["brier"] = float("nan")
    with pytest.raises(ValueError):
        evaluate()


def test_exact_distribution_uses_both_schedules_in_one_resampled_design():
    from scripts.adbot_gym4.adaptive.experience.linked_results import both

    assert both([3, -3]) == {
        "designs": 2,
        "deltas": [1.5, -1.5],
        "estimate": 0,
        "interval": [-1.5, 1.5],
        "enumerated": 4,
        "gains": 1,
        "losses": 1,
        "ties": 0,
    }
    assert both([0] * 8)["interval"] == [0, 0]
    for invalid in ([], [None], [False], [0] * 24):
        with pytest.raises(ValueError):
            both(invalid)


def test_browser_revision_comparison_preserves_budget_and_distinct_pairs(tmp_path):
    from scripts.adbot_gym4.adaptive.experience.pair_paths import compare

    order = [[n, b] for n in range(16) for b in (True, False)]
    rows = [
        dict(case=i, sampling=b, variant="shifted" if i % 2 else "stable",
             correct=1, supported=2, missed=1, distinct_reads=4, unsupported=0)
        for i, b in order
    ]
    before = tmp_path / "one"
    after = tmp_path / "two"
    first = dict(
        header=dict(order=order, budget=21, interrupt=None, source="listing", worker="reading"),
        trials=rows,
    )
    before.write_text(json.dumps(first))
    last = deepcopy(first)
    last["trials"][0].update(correct=2, missed=0)
    after.write_text(json.dumps(last))
    results = compare(before, after)
    assert results["comparison"][0]["correct"]["together"]["estimate"] == 0
    assert results["comparison"][1]["correct"]["together"]["estimate"] == 1 / 16
    for field in ("budget", "source", "worker", "interrupt"):
        broken = deepcopy(last)
        broken["header"][field] = "changed"
        after.write_text(json.dumps(broken))
        with pytest.raises(ValueError):
            compare(before, after)
    for change in (
        dict(correct=11),
        dict(case=16),
        dict(variant="shifted"),
        dict(sampling=1),
        dict(missed=1, supported=0, correct=-1),
        dict(distinct_reads=21),
    ):
        broken = deepcopy(last)
        broken["trials"][0].update(change)
        after.write_text(json.dumps(broken))
        with pytest.raises(ValueError):
            compare(before, after)
