"""Cross-check the report route, observed field bindings, and worker receipts."""
from contextlib import nullcontext
from copy import deepcopy
from itertools import permutations
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent import reports
from app.agent.claim_review import completion_digest, publishable
from app.agent.outcomes import backed_by_capture, bind_capture, quantity_request, quantity_verdict, receipt_for
from app.agent.report_contract import compile_report
from app.agent.report_review import build, digest
from test_qualification_report import SOURCE, capture, setup, table


@pytest.mark.parametrize("order", permutations(("Fee", "Supplier", "Region")))
def test_distinct_subjects_are_not_distinct_attributes(order):
    objective = f"List 2 suppliers where Fee <= 30. Include {', '.join(order)}."
    runner, spec = setup(objective)
    assert spec.columns == order and spec.identity == "Supplier"
    assert not capture(runner, spec, table([("15", "Owl", "Bay"), ("30", "owl", "Hill")],
                                          ("Fee", "Supplier", "Region"), label="Suppliers"))["records"]
    report = runner.memory["research_partial"]["report"]
    assert report["candidate_identities"] == report["disputed"] == 1
    assert not runner.memory["quantity_review"]["ready"]


@pytest.mark.parametrize("subject,field", [
    ("assemblies", "Assembly"), ("businesses", "Business"), ("boxes", "Box"),
    ("parks", "Park ID"), ("cities", "City name"), ("regions", "Region"),
])
def test_named_subject_precedes_attributes(subject, field):
    spec = compile_report(f"Find 2 {subject} where Score > 0. Include Score, Area and {field}.", {})
    assert spec.identity == field


def test_explicit_or_unambiguous_identity_required_for_conflicting_keys():
    objective = "List 2 towers where Height >= 25. Include Height, Name and ID."
    assert compile_report(objective, {}) is None
    for bad in ("Height", "Other"):
        assert compile_report(objective + f" Identify by {bad}.", {}) is None
    runner, spec = setup(objective, ["Identify by ID."])
    group = table([("T2", "Central", "43"), ("T3", "Central", "40")], ("ID", "Name", "Height"), label="Towers")
    assert spec.identity == "ID" and capture(runner, spec, group)["records"] == 2
    assert not compile_report(objective + " Identify by Name. Identify by ID.", {})


def test_residual_cannot_launder_a_metric_or_an_omitted_identity():
    assert compile_report("List 2 towers where Height > 9. Include Region and Height.", {}) is None
    spec = compile_report("List 2 towers where Height > 9. Include Location code and Height.", {})
    for row, labels in [
        (("Center", "20", "Mast"), ("Location code", "Height", "Tower")),
        (("Center", "20", "T4"), ("Location code", "Height", "Serial")),
        (("18 MW", "20"), ("Location code", "Height")),
    ]:
        assert not reports._projection(spec, table([row], labels, label="Towers"))
    ambiguous = compile_report("List 2 towers where Height > 9. Include Code, Network and Height.", {})
    assert not reports._projection(ambiguous, table([("N", "Central", "10")], ambiguous.columns, label="Towers"))


@pytest.mark.parametrize("actual", [
    "Closed", "CLOSED", "Closed indefinitely", "Partially Closed", "closed-temporarily", "Closed 2",
    "Unconfirmed", "Pending", "Mixed", "Unknown", "NA", "N/A", "-", "Maybe", "Not open", "closednow",
])
def test_uncertain_exclusions_do_not_prove_eligibility(actual):
    rule, = compile_report("List 2 offices where Status is not Closed. Include Status and Office.", {}).filters
    assert rule.met("Open")
    assert not rule.met(actual)


@pytest.mark.parametrize("op", ["!=", "is not"])
@pytest.mark.parametrize("value", ["0 USD", "2 USD", "0.000", "-0", "0.00", "1,000", "N/A", "zero", "1e5"])
def test_negative_scalar_requires_a_comparable_number(op, value):
    rule, = compile_report(f"Find 2 stores where Fee {op} 0. Include Fee and Store.", {}).filters
    assert rule.met("-0.01") and not rule.met(value)


def test_plain_equality_and_date_exclusion_are_typed_too():
    spec = compile_report("List 1 coupon where Discount = 0 and Expiry != 2028-02-29. "
                          "Include Discount, Expiry and Coupon.", {})
    fee, expiry = spec.filters
    assert fee.met("-0.00") and not fee.met("0%")
    assert expiry.met("2028-03-01") and not expiry.met("2028-02-29") and not expiry.met("2028-02-30")


@pytest.mark.parametrize("op,limit,candidate,expected", [
    ("<", "0", "-0.50 MW", True), ("<=", "4.5", "4.50 MW", True), (">=", "5", "6 mW", False),
    ("is at least", "1", "2", False), (">", "1", "2MW", False), ("is", "1", "1 MW", True),
    ("!=", "0", "0.000 MW", False), ("!=", "0", "0.10 MW", True), ("!=", "0", "1 W", False),
    ("!=", "0", "1 MW estimated", False), ("=", "5", "5 ㎿", False), ("=", "5", "5 mw", False),
])
def test_declared_units_must_match_verbatim(op, limit, candidate, expected):
    objective = f"Find 1 station where Output {op} {limit}. Include Output and Station."
    spec = compile_report(objective, {"success_criteria": ["Measure Output in MW."]})
    assert spec.filters[0].met(candidate) is expected


@pytest.mark.parametrize("clause", [
    "Measure Distance in km.", "Measure Station in USD.", "Measure Output in MW. Measure Output in mW.",
    "Measure Output in MW and send.", "Measure Output in MW later.", "Measure Output in never.",
])
def test_unit_declaration_must_bind_exactly_once(clause):
    objective = "List 1 station where Output > 5. Include Output and Station. "
    assert not compile_report(objective + clause, {})


def test_units_are_distinct_in_filters_headings_and_conflicting_rows():
    runner, spec = setup("List 1 station where Unit is MW. Include Unit, Capacity MW and Station.")
    assert not spec.filters[0].met("mW") and spec.filters[0].met("MW")
    row = ("MW", "7", "Cove")
    assert not reports._projection(spec, table([row], ("Unit", "Capacity mW", "Station"), label="Station"))
    group = table([row, ("mW", "7", "Cove")], spec.columns, label="Station")
    assert not capture(runner, spec, group)["records"]
    assert runner.memory["research_partial"]["report"]["disputed"] == 1


def _observe(runner, spec, value, step):
    page = {"url": SOURCE, "http_status": 200, "record_groups": [{"id": 2}]}
    group = table([("Pine", value, "Open")], ("Station", "Output", "Status"), label="Station")
    offered = reports.observe(spec, page, SimpleNamespace(structural_groups={2: group}))
    decision = reports.propose(runner, spec, page, offered)
    assert decision.capture.identity == 1  # source order differs from requested order
    source, rows = reports.capture(runner, spec, page, decision.capture, offered, step)
    bind_capture(runner.memory, source, rows)
    reports.retain(spec, runner.memory)
    return SimpleNamespace(id=step, observation=page, decision=decision.model_dump(), status="succeeded")


GOAL = "List 1 station where Status is Open. Include Output, Status and Station."


def _runner(goal):
    runner, spec = setup(goal)
    runner.id, runner.token = "report-check", None
    runner.objective, runner.options = goal, {"success_criteria": [goal]}
    runner.memory["planning"]["route"] = "report"
    return runner, spec


def _durable(monkeypatch, steps):
    session = Mock()
    session.scalars.side_effect = [[s.id for s in steps if s.decision["decision"] == "CAPTURE_RECORDS"], steps]
    monkeypatch.setattr(reports, "transaction", lambda: nullcontext(session))
    monkeypatch.setattr(reports, "owned_job", lambda *args: None)


def test_paired_observations_and_quantity_receipt_use_the_same_identity(monkeypatch):
    runner, spec = _runner(GOAL + " Recheck once for changes.")
    memory = runner.memory
    first = _observe(runner, spec, "10 mW", 7)
    reread = reports.propose(runner, spec, first.observation, {})
    second = SimpleNamespace(id=8, decision=reread.model_dump(), status="succeeded", outcome={"after_url": SOURCE})
    memory["report_recheck_step"] = 8
    latest = _observe(runner, spec, "10 MW", 9)
    _durable(monkeypatch, [first, second, latest])
    result = reports.complete(runner, spec, latest.observation)
    row, = result["structured_records"]
    assert result["report"]["changes"] == [
        {"field": "Output", "identity": "Pine", "before": "10 mW", "after": "10 MW",
         "evidence_ids": ["capture-7", "capture-9"]},
    ]
    assert row["identity"] == "Pine" and row["step_id"] == 9
    previous, current = result["evidence"]
    bindings = memory["capture_receipts"]
    assert backed_by_capture(row, current, bindings) and not backed_by_capture(row, previous, bindings)
    memory["completion_digest"] = completion_digest(result)
    assert publishable(result, memory, require_receipt=True)
    receipt = receipt_for(runner, SimpleNamespace(execution_state={}, snapshot={}), result, publishable=True)
    assert receipt["verified_count"] == 1 and receipt["outcome"] == "verified_complete"
    for mutation in ({"identity": "10 MW"}, {"fields": {**row["fields"], "Output": "10 mW"}}, {"step_id": 7}):
        forged = {**row, **mutation}
        verdict = quantity_verdict(quantity_request(GOAL), records=[forged], observations=result["evidence"],
                                   bindings=bindings, supported={"capture-7", "capture-9"})
        assert verdict["verified_count"] == 0 and verdict["outcome"] != "verified_complete"


@pytest.mark.parametrize("field", ["identity", "group", "fields"])
def test_recovery_verifies_selected_columns_in_the_original_step(monkeypatch, field):
    runner, spec = _runner(GOAL)
    step = _observe(runner, spec, "10 MW", 1)
    _durable(monkeypatch, [step])
    reports.reconcile(runner)
    altered = deepcopy(step)
    altered.decision["capture"][field] = [] if field == "fields" else 3
    _durable(monkeypatch, [altered])
    with pytest.raises(ValueError, match="durable observed step"):
        reports.reconcile(runner)


def test_old_first_column_checkpoint_cannot_attest_to_a_different_identity():
    runner, spec = _runner(GOAL)
    _observe(runner, spec, "10 MW", 1)
    batch, = runner.memory["report_capture"]
    batch.pop("identity_column")
    batch.pop("digest")
    batch["digest"] = digest(batch)
    with pytest.raises(ValueError, match="source schema"):
        build(spec, runner.memory, final=True)
