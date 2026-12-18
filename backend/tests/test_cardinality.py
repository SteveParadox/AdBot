"""The immutable interpretation is applied to both capture and publication."""
import pytest

from app.agent.outcomes import quantity_request, quantity_verdict


@pytest.mark.parametrize(("text", "low", "high"), [
    ("Retrieve the first six applicants.", 6, None),
    ("Identify 2,000 distinct items.", 2000, None),
    ("Give me the addresses of 90 customers.", 90, None),
    ("Find a list of no fewer than 8 awards.", 8, None),
    ("Show one hundred and four eligible grants.", 104, None),
    ("Gather one hundred forty-three descriptions.", 143, None),
    ("Collect three thousand five hundred and twenty-one entries.", 3521, None),
    ("Collect 8 of the eligible proposals.", 8, None),
    ("Identify more than four items.", 5, None),
    ("List 10 or more stores.", 10, None),
    ("Deliver 3–12 contacts.", 3, 12),
    ("Show 6 to 9 locations.", 6, 9),
    ("Provide between eight and twenty examples.", 8, 20),
    ("Give exactly 14 matches and return exactly 1 report.", 14, 14),
    ("Find 5 distinct observations and return exactly 1 spreadsheet.", 5, None),
    ("List 15 or fewer facilities.", 1, 15),
    ("List a maximum of 6 samples.", 1, 6),
    ("Provide fewer than four products.", 1, 3),
    ("Read the directory and return at least 13 names.", 13, None),
    ("Read the table and list 4+ workshops.", 4, None),
    ("Find at least nine and no more than 20 projects.", 9, 20),
])
def test_record_count_is_a_bound_on_the_request_not_the_output_format(text, low, high):
    bounds = quantity_request(text)
    assert bounds == {"minimum": low, "maximum": high}
    assert quantity_verdict(bounds, dataset_size=low)["outcome"] == "verified_complete"
    assert quantity_verdict(bounds, dataset_size=low-1)["outcome"] != "verified_complete"
    if high is not None:
        assert quantity_verdict(bounds, dataset_size=high+1)["outcome"] != "verified_complete"


@pytest.mark.parametrize("criterion", [
    "At least 17 entries.",
    "The report must contain 17 distinct suppliers.",
    "Include at least 17 suppliers.",
    "The final inventory must include 17 eligible suppliers.",
])
def test_an_independent_criterion_cannot_disappear(criterion):
    request = quantity_request("Find eligible suppliers.", [criterion])
    assert request["minimum"] == 17
    assert quantity_verdict(request, dataset_size=14)["outcome"] == "verified_partial"


@pytest.mark.parametrize("text", [
    "Identify 20 harvesters and 2 dealers.",
    "Identify 5 left gloves and 6 right gloves.",
    "Find five or nine projects.",
    "Collect 10 people from 3 divisions.",
    "Collect 10 companies, each with 3 contacts.",
    "Find at least 3 companies or 7 foundations.",
])
def test_a_total_cannot_verify_separate_scopes(text):
    bounds = quantity_request(text)
    assert bounds["unresolved_scope"]
    for total in [0, 1, 10, 100]:
        assert "count_scope" in quantity_verdict(bounds, dataset_size=total)["missing"]


@pytest.mark.parametrize("text", [
    "Find 3 hours of audio.", "Find 21.5 miles of trails.", "Show 2023 tax policy.",
    "Identify species recorded within 12 km.", "Return 7% of revenue.", "Explain 3D printing.",
])
def test_measurements_and_dates_are_not_requested_record_counts(text):
    assert not quantity_request(text)
