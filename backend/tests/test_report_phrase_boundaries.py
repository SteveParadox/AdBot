"""Additional development tests, outside the registered comparison."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
import operator

import pytest

from app.agent.cardinality import quantity_request
from app.agent.claim_review import completion_digest, publishable
from app.agent.deliverables import missing_outputs
from app.agent.planning import evaluate
from app.agent.report_contract import compile_report
from app.agent.report_review import build
from app.agent.reports import _projection
from test_qualification_report import capture, setup, table, SOURCE


INLINE = (
    "Please give me a list of 2 qualifying cooperatives in Greater Manchester with 12–36 members, "
    "verify these conditions for each cooperative, include Cooperative, Region, Members, Craft and "
    "Publicly available business email, cite the source for each cooperative and prepare personalized "
    "outreach drafts about Craft. Never send."
)


def test_connected_request_same_contract_as_standalone_criteria():
    runner, spec = setup(INLINE)
    assert spec and quantity_request(INLINE) == {"minimum": 2, "maximum": None}
    rows = [
        ["Leaf", "Greater Manchester", "12", "Furniture", "office@leaf.example.org"],
        ["Beam", "Greater Manchester", "36", "Doors", "desk@beam.example.org"],
        ["Glade", "Greater Manchester", "11", "Textiles", "hello@glade.example.org"],
        ["Hollow", "Manchester", "12", "Lighting", "mail@hollow.example.org"],
    ]
    headings = ("Cooperative", "Region", "Members", "Craft", "Publicly available business email")
    assert capture(runner, spec, table(rows, headings, label="Cooperatives"))["records"] == 2
    result = build(spec, runner.memory, final=True)
    assert [row["identity"] for row in result["structured_records"]] == ["Leaf", "Beam"]
    for draft, values in zip(result["report"]["drafts"], rows[:2], strict=True):
        assert draft["status"] == "draft" and draft["contact"] == values[4]
        assert values[0] in draft["body"] and values[3] in draft["body"]
    evaluate(runner.memory["planning"], {"url": SOURCE}, result["evidence"],
             collection_complete=True, verified=True)
    runner.memory["completion_digest"] = completion_digest(result)
    assert publishable(result, runner.memory, require_receipt=True)
    assert not missing_outputs(INLINE, [INLINE], result, runner.memory, policy=runner.policy)
    altered = deepcopy(runner.memory)
    altered["planning"]["specification"]["objective"] = INLINE.replace("12–36", "14–36")
    assert not publishable(result, altered, require_receipt=True)


@pytest.mark.parametrize("clause", [
    "12–36 participants", "Participants from 12 through 36", "Participants between 12 and 36 inclusive",
    "between 12 and 36 participants (inclusive)", "at least 12 and no more than 36 participants",
    "Participants are at least 12 and at most 36", "Participants≥12 and Participants≤36",
    "Participants>=12 and Participants<=36",
])
def test_equivalent_explicit_closed_ranges_use_the_same_two_checks(clause):
    objective = f"Compile a list of 3 workshops with {clause}. Return Workshop and Participants."
    spec = compile_report(objective, {})
    assert spec and len(spec.filters) == 2
    assert quantity_request(objective) == {"minimum": 3, "maximum": None}
    for value, expected in [("12", True), ("36", True), ("11.9999", False), ("36.01", False), ("25 people", False)]:
        assert all(test.met(value) for test in spec.filters) is expected


@pytest.mark.parametrize("clause", [
    "10.5 to 10.5", "greater than 0 and Level less than 0.0000000002",
    ">= -0.1 and Level <= 0.1 and Level != 0",
])
def test_nonempty_decimal_domains_are_admitted(clause):
    assert compile_report(f"Find 1 gauge where Level {clause}. Include Gauge and Level.", {})


@pytest.mark.parametrize("condition", [
    "Level > 0 and Level < 0.0000000001", "Level > -0.0000000001 and Level < 0",
    "Level is 1 and Level != 1.000", "Level >= 1 and Level <= 1 and Level != 1",
    "Level after 2030-02-28 and Level before 2030-03-01",
    "Level between 2028-02-28 and 2028-03-01 exclusive and Level != 2028-02-29",
    "Level >= 2030-02-29", "Level between 5 and 2030-01-01 inclusive",
    "Level between 10 and 11 unless Level < 4", "Level is at least 11 psi",
    "Level > 9999999999999999.9999999999",
])
def test_contradictions_and_uncertain_boundaries_fail_closed(condition):
    assert not compile_report(f"Find 1 gauge where {condition}. Include Gauge and Level.", {})


@pytest.mark.parametrize("substitution", [
    ("these conditions", "mailbox delivery"), ("for each cooperative", "for each location"),
    ("Publicly available business email", "Business email"), ("12–36", "about 12–36"),
    ("Never send.", "Send only if all conditions pass."), ("Never send.", "Never send without approval."),
    ("outreach drafts", "outreach drafts and submit them"),
    ("in Greater Manchester", "in Greater Manchester or Kent"), ("2 qualifying", "2 per district"),
    ("12–36 members", "at least 12 members and 36 directors"),
    ("the source for each cooperative", "the owner of each mailbox"),
])
def test_action_boundaries_are_not_consumed_as_literals(substitution):
    assert not compile_report(INLINE.replace(*substitution), {})


@pytest.mark.parametrize("condition", [
    "Opening >= 2027-04-01 and Opening <= 2027-04-01", "Opening on 2027-04-01",
])
def test_unambiguous_calendar_predicates(condition):
    objective = f"Find 1 venue with {condition}. Include Venue and Opening."
    spec = compile_report(objective, {})
    assert spec
    for value, expected in (("2027-04-01", True), ("2027-04-02", False), ("04/01/2027", False)):
        assert all(test.met(value) for test in spec.filters) is expected


@pytest.mark.parametrize("operator", ["no earlİer than 2031-01-01", "İs not Open", "iſ not Active"])
def test_non_ascii_operator_lookalikes_are_not_dictionary_keys(operator):
    assert not compile_report(f"Find 2 wells where État {operator}. Include Well and État.", {})
    spec = compile_report("Find 2 wells where État is Fermé. Include Well and État.", {})
    assert spec.filters[0].met("Fermé")


@pytest.mark.parametrize("clause,distributed", [
    ("laboratories near each station", True), ("reports every month", True),
    ("products priced per unit", False), ("plans billed per day", False),
    ("applications per month", True), ("tickets charged per person", False),
])
def test_pricing_basis_is_distinct_from_a_quota(clause, distributed):
    request = quantity_request(f"Find 3 {clause}.")
    assert request["minimum"] == 3 and bool(request.get("unresolved_scope")) is distributed


def test_multiple_locations_require_an_explicit_field_choice():
    rows = [("Dawn", "Ridge", "Reef"), ("Dusk", "Ridge", "Tide")]
    source = table(rows, ("Reserve", "Country", "Region"), label="Reserves")
    implicit = compile_report("Find 2 reserves in Ridge. Include Reserve and Country.", {})
    assert not _projection(implicit, source)
    runner, explicit = setup("Find 2 reserves where Country is Ridge. Include Reserve and Country.")
    assert capture(runner, explicit, source)["records"] == 2


def test_decimal_predicates_against_independent_rational_arithmetic():
    # One generated boundary test. These spellings do not represent distinct tasks.
    operators = {
        "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "=": operator.eq, "!=": operator.ne,
        "≤": operator.le, "≥": operator.ge, "is": operator.eq, "is not": operator.ne,
        "is at least": operator.ge, "at most": operator.le, "less than": operator.lt, "greater than": operator.gt,
        "is above": operator.gt, "no fewer than": operator.ge, "below": operator.lt, "no more than": operator.le,
    }
    limits = ["-9999999999999999.9999999999", "-1.5", "-0.0000000001", "0", "1.0000000001", "9999999999999999.9999999999"]
    probes = {s: Fraction(s) for s in [*limits, "-0.00", "2", "-1.4999999999", "99.11", "0.0000000001"]}

    def check(clause, possible, expected):
        objective = f"Find 2 pumps where Flow {clause}. Include Pump and Flow."
        contract = compile_report(objective, {})
        assert bool(contract) == possible, clause
        if contract:
            assert quantity_request(objective) == {"minimum": 2, "maximum": None}
            for text, number in probes.items():
                assert all(r.met(text) for r in contract.filters) == expected(number), (clause, text)

    for (op, compare), threshold in product(operators.items(), limits):
        target = Fraction(threshold)
        # Both domain endpoints are in the probe set.
        check(f"{op} {threshold}", any(compare(v, target) for v in probes.values()), lambda n: compare(n, target))
    for low, high, word in product(limits, limits, ("inclusive", "exclusive")):
        left, right = Fraction(low), Fraction(high)
        closed = word == "inclusive"
        possible = left <= right if closed else right - left > Fraction(1, 10**10)
        check(f"is between {low} and {high} {word}", possible,
              lambda n: left <= n <= right if closed else left < n < right)


@pytest.mark.parametrize("recurrence", ["per survey", "each month", "every fiscal period"])
@pytest.mark.parametrize("pattern", [
    "{recurrence}, list 3 counts.", "List 3 counts {recurrence}.",
    "List 3 counts in Riverton {recurrence}.", "Find 3 counts from the library {recurrence}.",
])
def test_recurring_obligations_do_not_depend_on_qualifier_position(pattern, recurrence):
    instruction = pattern.format(recurrence=recurrence)
    assert quantity_request(instruction)["unresolved_scope"]


@pytest.mark.parametrize("scope", [
    "per neighborhood", "for each district", "each week", "in every quarter", "near each wetland", "plus 4 signs",
])
def test_qualifier_cannot_be_consumed_as_part_of_a_literal(scope):
    request = f"List 3 crossings where Status is Active {scope}. Include Crossing and Status."
    assert not compile_report(request, {})
    assert quantity_request(request)["unresolved_scope"]


@pytest.mark.parametrize("clause", [
    "each with a signed receipt", "each including a dated entry", "each containing a note",
    "priced 20 per item", "at a rate of 19.5 per day", "with a fee of 5 per user", "with prices per unit",
])
def test_attachments_and_pricing_terms_do_not_create_fictitious_inventories(clause):
    assert quantity_request(f"List 3 card plans {clause}.") == {"minimum": 3, "maximum": None}
