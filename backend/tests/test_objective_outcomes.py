from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.agent.outcomes import (assess, backed_by_capture, bind_capture, quantity_request, quantity_verdict,
                                receipt_for)
from app.agent.routing import requested_operation


@pytest.mark.parametrize("wording, expected", [
    ("Find 100 qualifying businesses in a region, and prepare drafts.", (100, None)),
    ("Please give me a list of at least 10 verified sources", (10, None)),
    ("Gather exactly forty-two publications", (42, 42)),
    ("Show no more than 19 records", (1, 19)),
    ("Include one hundred suppliers", (100, None)),
    ("Compile 1,300 instrument records", (1300, None)),
    ("Find 3 machines under 5 kg", (3, None)),
    ("Show 2024 tax law", None),
    ("Find two hours of footage", None),
    ("List resources within 10 miles", None),
    ("Calculate 3 times 20", None),
    ("Find up to 3 shops", (1, 3)),
])
def test_cardinality_qualifiers(wording, expected):
    value = quantity_request(wording)
    assert (tuple(value.values()) if value else None) == expected


def test_restrictions_intersect_and_cannot_be_relaxed_by_rewording():
    a = "Identify at least 10 qualified businesses"
    assert requested_operation(a) == "enumeration"
    assert quantity_request(a, ["List 2 things", "Return up to 12 results"]) == {"minimum": 10, "maximum": 12}
    bounds = quantity_request(a, ["Provide exactly 4 vendors"])
    for size in (0, 4, 7, 10):
        assert quantity_verdict(bounds, dataset_size=size)["outcome"] != "verified_complete"
    with pytest.raises(ValueError):
        quantity_verdict(bounds, dataset_size=True)


def record_input():
    return {"records": [{"id": "Mill", "fields": {"value": 0}, "eligible": True, "evidence_ids": ["a"]}],
            "evidence": [{"id": "a", "source": "s", "quote": "Meter read 0", "verified": True}],
            "required_fields": ["value"], "required_ids": ["mill"]}


@pytest.mark.parametrize("params, verdict, missing", [
    ({}, "verified_complete", None),
    ({"required_count": 2}, "verified_partial", "record_count"),
    ({"required_fields": ["gone"]}, "insufficient_evidence", "required_records"),
    ({"required_ids": ["mine"]}, "verified_partial", "required_records"),
    ({"required_artifacts": ["a.pdf"]}, "verified_partial", "required_artifacts"),
    ({"constraints": ["zone"]}, "verified_partial", "constraints"),
    ({"pending_dependencies": ["check"]}, "verified_partial", "dependencies"),
    ({"contradictions": ["height"]}, "unresolved", "conflicts"),
    ({"external": {"requested": True, "authorized": False}}, "blocked_by_authorization", "authorization"),
    ({"external": {"requested": True, "authorized": True}}, "verified_partial", "external_confirmation"),
    ({"external": {"requested": True, "status": "unknown"}}, "external_outcome_unknown", "receipt"),
    ({"external": {"requested": True, "status": "verified"}}, "external_outcome_unknown", "receipt"),
    ({"external": {"requested": True, "authorized": True, "status": "verified", "receipt_id": "tx"}},
     "verified_complete", None),
    ({"failed": True}, "failed", "execution"),
    ({"required_count": False}, "unresolved", "inconsistent_evidence"),
    ({"evidence": [None]}, "unresolved", "inconsistent_evidence"),
])
def test_outcomes_are_derived_from_separate_observations(params, verdict, missing):
    receipt = assess({**record_input(), **params})
    assert receipt["outcome"] == verdict
    if missing is not None:
        assert missing in receipt["missing"]


def test_nonfinite_missing_forged_conflicting_and_duplicated_rows_do_not_count():
    params = record_input()
    row = params["records"][0]
    for invalid in (None, float("nan"), "  ", float("inf"), [], {}):
        row["fields"]["value"] = invalid
        assert assess(params)["verified_count"] == 0
    row["fields"]["value"] = "zero"
    params["records"].append({**row, "id": "MILL "})
    params["required_count"] = 2
    reduced = assess(params)
    assert (reduced["verified_count"], reduced["duplicate_count"], reduced["outcome"]) == (1, 1, "verified_partial")
    params["records"][1]["fields"] = {"value": "nonzero"}
    assert assess(params)["outcome"] == "unresolved"
    params["records"].pop()
    params["evidence"][0]["verified"] = 1
    assert assess(params)["verified_count"] == 0
    params["evidence"].append(params["evidence"][0])
    assert assess(params)["outcome"] == "unresolved"


def bound_data():
    rows = [{"step_id": 4, "source_url": "https://test.invalid/items",
             "identity": name, "fields": {"A": name, "B": volume, "C": country},
             "observed_excerpts": [name, volume, country], "classification": "match", "classification_evidence": volume}
            for name, volume, country in (("Shop", "18", "LV"), ("Book", "21", "CH"))]
    source = {"id": "capture-4", "quote": "Shop | 18 | LV\nBook | 21 | CH", "step_id": 4, "url": rows[0]["source_url"]}
    memory = {"evidence": [source]}
    bind_capture(memory, source, rows)
    return memory, {"structured_records": rows, "evidence": [source], "verification": {
        "checks": [{"met": True, "evidence_ids": ["capture-4"]}]}}


@pytest.mark.parametrize("mutation", ["identity", "provenance", "field", "swap", "step", "excerpt", "missing", "preview"])
def test_capture_is_bound_to_exact_fields_and_source_even_when_values_still_occur(mutation):
    memory, result = bound_data()
    bindings = memory["capture_receipts"]
    row, second = result["structured_records"]
    proof = result["evidence"][0]
    task = SimpleNamespace(memory=memory, objective="Find 2 items", options={})
    job = SimpleNamespace(execution_state={}, snapshot={})
    assert backed_by_capture(row, proof, bindings)
    assert receipt_for(task, job, result, publishable=True)["outcome"] == "verified_complete"
    if mutation == "identity":
        row["identity"] = second["identity"]
    elif mutation == "provenance":
        row["source_url"] += "?page=2"
    elif mutation == "field":
        row["fields"]["B"] = second["fields"]["B"]
    elif mutation == "swap":
        row["fields"]["B"], row["fields"]["C"] = row["fields"]["C"], row["fields"]["B"]
    elif mutation == "step":
        row["step_id"] = 5
    elif mutation == "excerpt":
        row["classification_evidence"] = second["fields"]["B"]
    elif mutation == "missing":
        bindings.clear()
    elif mutation == "preview":
        proof["quote"] += " | Extra"
    assert not backed_by_capture(row, proof, bindings)
    assert receipt_for(task, job, result, publishable=True)["outcome"] != "verified_complete"


def test_partial_is_recounted_before_publication_and_uncertainty_has_priority():
    memory, result = bound_data()
    result["partial"] = True
    memory.update(research_partial=deepcopy(result), quantity_review={"outcome": "verified_partial", "verified_count": 2})
    task = SimpleNamespace(memory=memory, objective="Find 3 items", options={})
    job = SimpleNamespace(execution_state={}, snapshot={})
    receipt = receipt_for(task, job, result, publishable=False)
    assert (receipt["outcome"], receipt["verified_count"], receipt["required_count"]) == ("verified_partial", 2, 3)
    memory["evidence"].clear()
    assert receipt_for(task, job, result, publishable=False)["verified_count"] == 0
    job.execution_state = {"uncertain_effect": True}
    memory["evidence"].append(None)
    assert receipt_for(task, job, result, publishable=False)["outcome"] == "external_outcome_unknown"


@pytest.mark.parametrize("external", [
    None, [], False, 0, "", {"requested": "true", "authorized": False},
    {"requested": 1, "authorized": 1}, {"requested": False, "status": "verified", "receipt_id": "event"},
    {"status": "verified", "receipt_id": "event"}, {"requested": False, "authorized": True},
    {"requested": False, "receipt_id": "stale"}, {"requested": False, "status": "malformed"},
    {"requested": False, "status": "pending", "request": True},
])
def test_malformed_effect_cannot_disappear_behind_valid_evidence(external):
    receipt = assess({**record_input(), "external": external})
    assert receipt["outcome"] == "unresolved"
    assert "inconsistent_evidence" in receipt["missing"]


@pytest.mark.parametrize("external", [{}, {"requested": False}, {"requested": False, "authorized": False}])
def test_no_external_requirement_preserves_read_only_completion(external):
    assert assess({**record_input(), "external": external})["outcome"] == "verified_complete"


@pytest.mark.parametrize("block", ["requires_authorization", "authorization_restriction", "policy_restriction"])
def test_no_receipt_expected_for_blocked_request_unless_outcome_uncertain(block):
    task = SimpleNamespace(objective="Submit the registration.", options={},
                           memory={"planning": {"replans": [{"classification": block}]}})
    job = SimpleNamespace(execution_state={}, snapshot={})
    receipt = receipt_for(task, job, {}, publishable=False)
    assert receipt["outcome"] == "blocked_by_authorization"
    assert receipt["missing"] == ["authorization"]
    task.memory["planning"]["replans"].append({"classification": "timeout"})
    assert receipt_for(task, job, {}, publishable=False)["outcome"] == "insufficient_evidence"
    task.memory["planning"]["replans"].pop()
    job.execution_state = {"uncertain_effect": True}
    assert receipt_for(task, job, {}, publishable=False)["outcome"] == "external_outcome_unknown"


def test_corrupt_effect_checkpoint_retains_unknown_instead_of_raising():
    task = SimpleNamespace(objective="Submit the registration.", options={}, memory={})
    job = SimpleNamespace(execution_state=["broken"], snapshot={})
    assert receipt_for(task, job, {}, publishable=False)["outcome"] == "external_outcome_unknown"
