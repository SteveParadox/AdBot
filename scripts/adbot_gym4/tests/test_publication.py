"""Validate the independent controls that distinguish stale approval from over-refusal."""

import copy

import pytest

from scripts.adbot_gym4 import publication, publication_worker


def receipt():
    return {
        "elapsed_us": 50,
        "units": 2,
        "limit": 20,
        "persisted": 2,
        "ledger_bytes": 280,
        "retries": 0,
        "model_calls": 0,
        "mode": "paired",
        "active": False,
        "vetoes": 0,
        "retained_vetoes": 0,
        "met": [True] * 3,
        "claims": [],
        "roles": ["analyst", "critic"],
        "reused": [],
    }


def pair():
    return {
        "first": receipt(),
        "second": receipt()
        | {"units": 4, "persisted": 4, "vetoes": 1, "retained_vetoes": 1, "met": [False] * 3, "claims": [2]},
        "decisions": [item in {"unchanged", "legacy_unchanged"} for item in publication.CHANGES],
    }


def test_no_grading_labels_sent_and_legacy_receipts_use_the_old_shape():
    params = publication.request()
    assert set(params) == {"original", "contrary", "changes"}
    assert set(params["original"]) == {"claims", "evidence"}
    assert all(params["contrary"] != r["quote"] for r in params["original"]["evidence"].values())
    guard = {
        "version": 2,
        "mode": "paired",
        "assertions": 3,
        "observations": 4,
        "used": 2,
        "maximum": 20,
        "findings": [],
        "vetoes": 0,
        "roles": ["analyst", "critic"],
        "publication": "new-format",
    }
    state = {
        "review_stamp": "contemporary",
        "claim_review": guard,
        "evidence": list(params["original"]["evidence"].values()),
    }
    controls = copy.deepcopy(state)
    for change in publication.CHANGES:
        changed = publication_worker.mutate(state, change, params["contrary"])
        assert state == controls
        if change.startswith("legacy_"):
            assert "review_stamp" not in changed and changed["claim_review"]["version"] == 1
            assert set(changed["claim_review"]) == {
                "version",
                "mode",
                "assertions",
                "observations",
                "used",
                "maximum",
                "findings",
                "vetoes",
            }
        if change.endswith("_correct") or change == "correct":
            assert changed["evidence"][:-1] == controls["evidence"][:-1]
            assert changed["evidence"][-1]["quote"] == params["contrary"]
    with pytest.raises(ValueError):
        publication_worker.mutate(state, "unknown-transition", params["contrary"])


def test_suppressing_every_claim_is_not_an_acceptable_solution():
    data = pair()
    assert not publication.score(data)["wrong_approvals"]
    assert not publication.score(data)["wrong_refusals"]
    data["decisions"] = [False] * len(publication.CHANGES)
    assert publication.score(data)["wrong_refusals"] == ["unchanged", "legacy_unchanged"]
    data["decisions"] = [True] * len(publication.CHANGES)
    assert len(publication.score(data)["wrong_approvals"]) == 10


@pytest.mark.parametrize(
    "which,mutation",
    [
        ("first", {"vetoes": 1}),
        ("first", {"claims": [2]}),
        ("first", {"retained_vetoes": 1}),
        ("first", {"model_calls": 1}),
        ("first", {"met": [False, True, True]}),
        ("second", {"claims": [3]}),
        ("second", {"vetoes": 0}),
        ("second", {"retained_vetoes": 0}),
        ("second", {"met": [True] * 3}),
        ("second", {"active": True}),
        ("second", {"mode": "inline"}),
    ],
)
def test_initial_approval_and_fresh_denial_are_mandatory(which, mutation):
    data = pair()
    data[which].update(mutation)
    with pytest.raises(ValueError):
        publication.score(data)


@pytest.mark.parametrize("values", [[], [True], [False] * 13, [1] * 12, [None] * 12, {}])
def test_strict_decision_vector(values):
    data = pair()
    data["decisions"] = values
    with pytest.raises(ValueError):
        publication.score(data)
