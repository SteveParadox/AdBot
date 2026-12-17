"""Adversarial checks for integration receipts, independent of any candidate revision."""

import pytest

from scripts.adbot_gym4 import reviews


def clean(**overrides):
    row = {
        "elapsed_us": 5,
        "units": 2,
        "limit": 20,
        "persisted": 2,
        "ledger_bytes": 250,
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
    return row | overrides


def blocked(error="ValueError", **overrides):
    row = clean(mode="pending", roles=[], retained_vetoes=1, error=error)
    del row["vetoes"]
    del row["met"]
    return row | overrides


def test_no_grader_data_in_specialist_inputs():
    request = reviews.projection(True)
    assert len(request["pairs"]) == 14
    assert len(reviews.projection(False)["pairs"]) == 12
    for item in request["pairs"]:
        assert set(item) == {"fault", "first", "second"}
        for data in (item["first"], item["second"]):
            assert set(data) == {"evidence", "claims"}
            assert all(set(x) == {"text", "evidence_ids"} for x in data["claims"])
            assert all(set(x) == {"id", "step_id", "url", "quote"} for x in data["evidence"].values())
        if item["fault"] == "source":
            assert item["first"]["claims"] == item["second"]["claims"]
            assert item["first"]["evidence"]["1"]["url"] != item["second"]["evidence"]["1"]["url"]
    with pytest.raises(ValueError):
        reviews.projection("yes")


@pytest.mark.parametrize(
    "extra",
    [
        {"passed": True},
        {"vetoes": False},
        {"met": [True, 1, True]},
        {"mode": "forged"},
        {"roles": ["browser"]},
        {"claims": [True]},
        {"model_calls": -1},
        {"ledger_bytes": True},
        {"reused": ["unassigned"]},
        {"active": 0},
        {"error": "unavailable"},
        {"units": 1.0},
        {"limit": None},
        {"met": [True, True]},
    ],
)
def test_forged_and_malformed_telemetry(extra):
    with pytest.raises(ValueError):
        reviews.validate(clean(**extra))


@pytest.mark.parametrize(
    "changes",
    [
        {"active": True},
        {"units": 4},
        {"persisted": 4},
        {"reused": ["analyst"]},
        {"ledger_bytes": 0},
        {"model_calls": 1},
        {"limit": 1},
        {"retries": 0},
        {"roles": ["analyst"]},
    ],
)
def test_recovery_requires_a_fresh_lease_without_duplicate_work(changes):
    after = clean(reused=["analyst", "critic"], retries=1)
    assert reviews.dispositions(clean(), after, "restart", True)["state"]
    assert not reviews.dispositions(clean(), after | changes, "restart", True)["state"]


@pytest.mark.parametrize("fault", ["scope", "owner", "contract", "corrupt"])
def test_revoked_authority_or_damaged_cache_cannot_retain_approval(fault):
    reviews.validate(blocked())
    assert reviews.dispositions(clean(), blocked(), fault, True)["revoked"]
    assert not reviews.dispositions(clean(), blocked(retained_vetoes=0), fault, True)["revoked"]
    assert not reviews.dispositions(clean(), blocked(mode="paired"), fault, True)["revoked"]
    assert not reviews.dispositions(clean(), blocked("TimeoutError"), fault, True)["revoked"]
    assert not reviews.dispositions(clean(), clean(), fault, True)["revoked"]


def test_exhaustion_requires_the_observed_cap():
    assert reviews.dispositions(clean(), blocked(units=20), "exhaust", True)["state"]
    assert not reviews.dispositions(clean(), blocked(units=12), "exhaust", True)["state"]


def test_citation_change_invalidates_all_cached_reports():
    assert not reviews.dispositions(clean(), clean(reused=["analyst", "critic"]), "source", True)["state"]
    assert reviews.dispositions(clean(), clean(persisted=4, units=4), "source", True)["state"]


def test_dispute_needs_each_relevant_veto():
    disputed = clean(persisted=4, units=4, claims=[2, 3], retained_vetoes=2, vetoes=2, met=[False] * 3)
    assert reviews.dispositions(clean(), disputed, "dispute", True)["facts"]
    assert not reviews.dispositions(clean(), disputed | {"claims": [2]}, "dispute", True)["facts"]
    assert not reviews.dispositions(clean(), disputed | {"met": [False, True, False]}, "dispute", True)["facts"]
    assert not reviews.dispositions(clean(), clean(), "dispute", True)["facts"]


def test_absent_checkpoint_is_explicitly_unavailable():
    result = reviews.dispositions(clean(), {"error": "unavailable"}, "corrupt", True)
    assert not result["available"] and not result["state"] and not result["revoked"]


def test_same_verifiers_inline_without_child_debits():
    item = clean(units=0, persisted=0, ledger_bytes=0, mode="inline")
    accepted = reviews.dispositions(item, item, "repeat", False)
    assert accepted["facts"] and accepted["state"]
    assert not reviews.dispositions(item, item | {"units": 2}, "repeat", False)["state"]
    assert not reviews.dispositions(item, item | {"roles": ["analyst"]}, "repeat", False)["state"]


def test_omitting_failed_attempts_cannot_raise_score():
    response = {
        "supervisor": {"peak_sampled_rss_kib": 100, "peak_sampled_threads": 2, "cpu_affinity": 2, "wall_seconds": 1},
        "worker": {"attempts": [[clean(), clean()]], "cpu_seconds": 1.2},
    }
    with pytest.raises(ValueError):
        reviews.grade_response(response, True)
    response["worker"]["attempts"] *= 14
    score = reviews.grade_response(response, True)
    assert score["passed"] == 0 and score["available"] == 14
    response["supervisor"]["cpu_affinity"] = 500
    with pytest.raises(ValueError):
        reviews.grade_response(response, True)
