"""Development probes for typed qualification, independent of any model or web page."""

import pytest

from app.agent.cardinality import quantity_request
from app.agent.outcomes import quantity_verdict
from app.agent.planning import specification
from app.agent.report_contract import compile_report
from app.agent.routing import select_route


@pytest.mark.parametrize("objective,criteria,minimum,maximum,examples", [
    pytest.param(
        "Find exactly 2 solar arrays in Highland with 12 to 35 panels. "
        "Return a structured report with Name, Region and Panels.",
        [], 2, 2,
        [({"Region": "Highland", "Panels": "12"}, True), ({"Region": "Highland", "Panels": "35"}, True),
         ({"Region": "Highland", "Panels": "36"}, False), ({"Region": "Lowland", "Panels": "35"}, False)],
        id="geography_and_range",
    ),
    pytest.param(
        "List three scholarships whose Award is between 600 and 1800 inclusive.",
        ["For each scholarship, show Scholarship, Award, Deadline and Eligibility.",
         "Require Deadline on or after 2031-08-09 and Eligibility is Graduate.",
         "Cite the source for each scholarship."], 3, None,
        [({"Award": "600", "Deadline": "2031-08-09", "Eligibility": "Graduate"}, True),
         ({"Award": "1800", "Deadline": "2031-08-10", "Eligibility": "Graduate"}, True),
         ({"Award": "800", "Deadline": "2031-08-08", "Eligibility": "Graduate"}, False),
         ({"Award": "800", "Deadline": "2031-08-09", "Eligibility": "Undergraduate"}, False),
         ({"Award": "599.99", "Deadline": "2031-08-09", "Eligibility": "Graduate"}, False)],
        id="explicit_eligibility_and_deadline",
    ),
    pytest.param(
        "Identify 2 studies with Sample size of at least 500 and Publication date before 2030-12-31; "
        "include Study, Sample size, Publication date and Design. Only include studies where Design is Randomized.",
        [], 2, None,
        [({"Sample size": "500", "Publication date": "2030-12-30", "Design": "Randomized"}, True),
         ({"Sample size": "490", "Publication date": "2030-12-30", "Design": "Randomized"}, False),
         ({"Sample size": "500", "Publication date": "2030-12-31", "Design": "Randomized"}, False),
         ({"Sample size": "500", "Publication date": "2030-12-30", "Design": "Observational"}, False)],
        id="study_conjunction",
    ),
    pytest.param(
        "Gather at least 8 readings where Temperature is between -5.5 and 20.1 exclusive. "
        "Include Reading and Temperature. Measure Temperature in C.",
        [], 8, None,
        [({"Temperature": "-5.49 C"}, True), ({"Temperature": "20.099 C"}, True),
         ({"Temperature": "-5.5 C"}, False), ({"Temperature": "20.1 C"}, False),
         ({"Temperature": "10 c"}, False), ({"Temperature": "10"}, False)],
        id="open_signed_interval_exact_unit",
    ),
    pytest.param(
        "Collect 2 grants with Deadline between 2028-02-28 and 2028-03-01 inclusive, "
        "and Funding greater than 3000. Include Grant, Deadline and Funding.",
        [], 2, None,
        [({"Deadline": "2028-02-29", "Funding": "3000.01"}, True),
         ({"Deadline": "2028-02-29", "Funding": "3000"}, False),
         ({"Deadline": "2028-02-30", "Funding": "4000"}, False),
         ({"Deadline": "2028-03-02", "Funding": "4000"}, False)],
        id="leap_day_and_strict_amount",
    ),
    pytest.param(
        "Please list 5 qualifying ports with at least 15 berths and no more than 40 cranes. "
        "Return Port, Berths, Cranes and Country. Only include ports where Country is Portugal.",
        [], 5, None,
        [({"Berths": "15", "Cranes": "40", "Country": "Portugal"}, True),
         ({"Berths": "14", "Cranes": "40", "Country": "Portugal"}, False),
         ({"Berths": "25", "Cranes": "41", "Country": "Portugal"}, False),
         ({"Berths": "17", "Cranes": "20", "Country": "Spain"}, False)],
        id="two_attribute_numbers",
    ),
    pytest.param(
        "Show exactly 3 venues where Capacity >= 20 and City is Milan. Include Venue, City and Capacity.",
        [], 3, 3,
        [({"Capacity": "20", "City": "Milan"}, True), ({"Capacity": "19", "City": "Milan"}, False),
         ({"Capacity": "20", "City": "Milan County"}, False)],
        id="legacy_control",
    ),
])
def test_bound_request_across_admission_and_planning(objective, criteria, minimum, maximum, examples):
    options = {"success_criteria": criteria}
    contract = compile_report(objective, options)
    assert contract is not None and contract.count == minimum
    assert select_route(objective, options).name == "report"
    expected = {"minimum": minimum, "maximum": maximum}
    assert quantity_request(objective, criteria) == expected
    assert specification(objective, criteria, options, ["example.invalid"])["quantity"] == expected
    for values, eligible in examples:
        assert {rule.field for rule in contract.filters} == set(values)
        assert all(rule.met(values[rule.field]) for rule in contract.filters) is eligible
    assert not compile_report(objective, options, has_dataset=True)
    assert not compile_report(objective, dict(options, output_format="csv"))
    assert not compile_report(objective, dict(options, approved_post_search=[{"method": "POST"}]))


@pytest.mark.parametrize("request_text", [
    pytest.param("Find 2 labs in Ridge. Include Lab, Region and Country.", id="ambiguous_geography"),
    pytest.param("Find 2 labs in Ridge. Include Lab and Specialty.", id="missing_geography"),
    pytest.param("Find 2 labs near Ridge. Include Lab and Region. Return a report.", id="unsupported_distance"),
    pytest.param("Find 2 labs in Ridge or Delta. Include Lab and Region.", id="disjunction"),
    pytest.param("Find 2 labs with at least 20 staff. Include Lab and Staff count.", id="unbound_field"),
    pytest.param("Find 2 labs with 20 to 5 staff. Include Lab and Staff.", id="descending_interval"),
    pytest.param("Find 2 labs where Staff > 30 and Staff <= 30. Include Lab and Staff.", id="empty_domain"),
    pytest.param("Find 2 labs where Staff is Large and Staff <= 30. Include Lab and Staff.", id="mixed_types"),
    pytest.param("Find 2 labs where City is Rome and City is Milan. Include Lab and City.", id="conflicting_labels"),
    pytest.param("Find 2 labs where Status is Active and Status is not Active. Include Lab and Status.",
                 id="excluded_label"),
    pytest.param("Find 2 labs where Staff is between 10 and 20. Include Lab and Staff.", id="boundary_unclear"),
    pytest.param("Find 2 labs with 10 to 20 staff. Include Lab and Staff. Require accreditation.",
                 id="unverifiable_condition"),
    pytest.param("Find 2 labs per district where Staff > 1. Include Lab and Staff.", id="grouping"),
    pytest.param("Find 2 labs and 4 agencies where Staff > 1. Include Name and Staff.", id="two_populations"),
    pytest.param("Find 2 qualifying labs. Include Lab and Region. Return a report.", id="unspecified_qualification"),
    pytest.param("Find 2 labs where Status is Active. Include Lab and Status. Verify independent sources.",
                 id="unverified_independence"),
    pytest.param("Find 2 labs with 10 to 20 staff. Include Lab, Staff, Public email and Specialty. "
                 "Draft a personalized email for each agency about Specialty. Do not send.", id="wrong_entity"),
    pytest.param("Find 2 labs with 10 to 20 staff. Include Lab, Staff, Email and Specialty. "
                 "Draft a personalized email for each lab about Specialty. Do not send.", id="private_address"),
    pytest.param("Find 2 labs in Ridge. Include Lab, Region, Public email and Specialty. "
                 "Draft a personalized email for each lab about Specialty. Send to the verified addresses.",
                 id="send_instruction"),
    pytest.param("Find 2 labs. Include Lab, Status and Public email. Prepare drafts about Status. "
                 "Verify all email addresses are deliverable.", id="mailbox_verification"),
    pytest.param("Find 2 labs where Staff > 1. Include Lab and Staff. Cite two sources for each lab.",
                 id="per_row_corroboration"),
])
def test_unverified_qualification_or_permission_is_not_compiled(request_text):
    assert compile_report(request_text, {}) is None


@pytest.mark.parametrize("instruction", [
    "Find 2 facilities per district.", "Collect 6 courses for each campus.",
    "Identify three open roles in each department.", "List 5 permits for every country.",
    "Find 4 manufacturers and 3 suppliers.", "Collect 3 companies, each with 2 directors.",
    "Find 8 novels with 3 reviews and at least 2 translations.",
])
def test_one_total_cannot_verify_distributed_inventory(instruction):
    bounds = quantity_request(instruction)
    assert bounds.get("unresolved_scope")
    assert "count_scope" in quantity_verdict(bounds, dataset_size=80)["missing"]


@pytest.mark.parametrize("instruction,expected", [
    ("Find between 6 and 10 laboratories.", {"minimum": 6, "maximum": 10}),
    ("List 2 products with price per unit under 50.", {"minimum": 2, "maximum": None}),
    ("Find 2 businesses. Return a draft for each business.", {"minimum": 2, "maximum": None}),
    ("Collect 4 observations. Cite the source for each observation.", {"minimum": 4, "maximum": None}),
    ("Find 4 workshops where Fee < 90. Include Workshop and Fee.", {"minimum": 4, "maximum": None}),
    ("Return 4 publications and include 1 table.", {"minimum": 4, "maximum": None}),
    ("Show 12 USD per hour.", None), ("Find 3 km per hour.", None),
])
def test_rate_output_and_count_controls(instruction, expected):
    assert quantity_request(instruction) == expected
