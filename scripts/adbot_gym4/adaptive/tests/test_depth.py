from random import Random

import pytest

from scripts.adbot_gym4.adaptive.depth import ARMS, compare_runs
from scripts.adbot_gym4.adaptive.trial import RULES, canonical, digest, source


def test_paired_hypothesis_comparison_keeps_timing_replays_out_of_population():
    ids = ["a", "b", "c"]
    cases = {
        i: dict(id=i, objective="Find upright objects.", passages=[{"id": i}])
        for i in ids
    }
    labels = {
        i: dict(
            id=i,
            label=t,
            domain=i,
            difficulty="simple",
            evidence=[i],
            flags=[],
            paraphrase=None,
            counterfactual=None,
            contradiction=t == "nonmatch",
        )
        for i, t in zip(ids, ("match", "nonmatch", "unknown"), strict=True)
    }
    raw = {}
    for seed in RULES["order_seeds"]:
        order = ids.copy()
        Random(seed).shuffle(order)
        for mode in ARMS:
            rows = [
                dict(
                    actual=dict(
                        label=labels[i]["label"],
                        level=1,
                        evidence=[0] if mode != "shallow" else [],
                    ),
                    elapsed_us=100,
                )
                for i in order
            ]
            raw[f"{mode}-{seed}"] = dict(
                arm=mode, source=source(), order=digest(canonical(order)), rows=rows
            )
    study = compare_runs(cases, labels, raw, {"count": 3}, "unit")
    assert study["comparisons"]["shallow"]["changes"]["gained"] == 3
    assert study["comparisons"]["deep"]["changes"]["both_passed"] == 3
    assert study["measurements"]["adaptive"]["attempts"] == 9
    assert (
        study["measurements"]["adaptive"]["metrics"]["correct_with_evidence"]["d"] == 3
    )
    rows[0]["actual"]["label"] = (
        "unknown" if rows[0]["actual"]["label"] != "unknown" else "match"
    )
    with pytest.raises(ValueError, match="deterministic"):
        compare_runs(cases, labels, raw, {"count": 3}, "unit")
