"""Invariants checked on synthetic inputs before applying the policy."""

from types import SimpleNamespace

import pytest

from selective import Proposal, decide, propose, select, validation_policy


def test_threshold_cannot_relabel_or_restore_missing_decision():
    cut = {"match": 0.85, "nonmatch": None}
    assert decide(propose(None), cut) == "unknown"
    assert decide(propose([1, 2, 3]), cut) == "unknown"
    assert decide(Proposal("nonmatch", 1.0), cut) == "unknown"
    assert decide(Proposal("match", 0.85), cut) == "match"
    assert decide(Proposal("match", 0.84), cut) == "unknown"
    with pytest.raises(ValueError):
        propose([0, float("nan"), 1])


def test_removing_a_large_favorable_catalog_can_veto_a_threshold():
    good = (Proposal("match", 0.91), "match")
    wrong = (Proposal("match", 0.95), "unknown")
    rows = {"a": [good] * 1000, "b": [good] * 8 + [wrong], "c": [good] * 8 + [wrong]}
    assert select(rows) == {"match": None, "nonmatch": None}
    assert select({"a": [good], "b": [good]})["match"] == 0.90


def test_scores_are_not_rebalanced_across_signs():
    good = (Proposal("nonmatch", 0.91), "nonmatch")
    wrong = (Proposal("nonmatch", 0.95), "unknown")
    rows = {"a": [good] * 4 + [wrong], "b": [good] * 4 + [wrong]}
    assert select(rows) == {"match": None, "nonmatch": 0.90}


def test_no_diagnostic_examples_or_shortened_receipts():
    proposal = Proposal("match", 0.73)
    with pytest.raises(ValueError):
        validation_policy([SimpleNamespace(split="controls")], [proposal])
    with pytest.raises(ValueError):
        validation_policy([], [proposal])
