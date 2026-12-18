"""Short-field dispute checks across selection, review and durable recovery."""
import pytest

from app.agent.claim_review import _Counterevidence, challenge
from app.agent.research import capture_evidence, ranked_chunks
from app.agent.review_protocol import Assertion


def observed(rows):
    return {str(i): {"id": str(i), "quote": quote, "heading": heading, "step_id": step,
                     "extraction_method": "rendered_dom", "url": "https://catalog.example/registry"}
            for i, (quote, heading, step) in enumerate(rows)}


def disputed(rows):
    quotes = tuple((key, row["quote"]) for key, row in rows.items())
    target = Assertion(1, quotes[0][1], ("0",))
    return bool(challenge([(1, target.text)], _Counterevidence(quotes, rows, [target])))


@pytest.mark.parametrize("field,other,conflict", [
    ("Price: $30", "Price: $44", True),
    ("Price: $30", "Price: $30.00", False),
    ("Owner: Jasper", "Owner: Sage", True),
    ("Owner: Jasper", "Reviewer: Fraser", False),
    ("Inventory code: HK-922", "Record status: withdrawn", True),
    ("Inventory code: HK-922", "Correction: use HK-912 instead", True),
    ("Inventory code: HK-922", "Validity: uncertain", True),
    ("Inventory code: HK-922", "Shipment: cancelled", False),
])
def test_scoped_field_conflicts_require_a_common_observed_subject(field, other, conflict):
    direct = (field, "North hall", 2)
    assert disputed(observed([direct, (other, "North hall", 2)])) is conflict
    assert not disputed(observed([direct, (other, "East hall", 2)]))
    assert not disputed(observed([direct, ("Warning: withdrawn", "North hall", 3)]))


def test_two_unrelated_headings_cannot_hide_a_conflict_in_the_observed_record():
    rows = [("Cost: €12", "Basin", 1), ("Cost: €18", "Bin", 1), ("Cost: €29", "Shelf", 1)]
    assert not disputed(observed(rows))
    assert disputed(observed([*rows, ("Cost: €24", "Basin", 1)]))


@pytest.mark.parametrize("notice", [
    "Record status: withdrawn", "Correction: the listed code is incorrect", "Warning: data are placeholders",
    "The clerk replaced HK-922 yesterday.", "Record was deleted.", "Current value: AT-211 replaces HK-922",
    "Erratum: HK-922 is a transcription error", "Inventory note: code assignment is incomplete",
])
def test_capture_includes_an_invalidating_field_without_assuming_it_supports_the_objective(notice):
    question = "What is the inventory code of Ridge Lake?"
    title = "Ridge Lake"
    chunks = ranked_chunks(
        [{"heading": title, "quote": text} for text in ["Inventory code: HK-922", notice]],
        question, title)
    page = {"url": "https://catalog.example/", "research_chunks": chunks, "title": title}
    store = []
    assert capture_evidence(page, store, 1, [], [question]) == 2
    assert all(row["verification_status"] == "candidate" for row in store)
    index = {row["id"]: row for row in store}
    target = next(row for row in store if row["quote"] == "Inventory code: HK-922")
    claim = Assertion(1, target["quote"], (target["id"],))
    counter = _Counterevidence(tuple((k, row["quote"]) for k, row in index.items()), index, [claim])
    assert challenge([(1, target["quote"])], counter)


@pytest.mark.parametrize("other,expected", [
    ("Replace value 7 with 8", True), ("7 was misprinted.", True), ("17 was misprinted.", False),
    ("Reference: 12.7 is invalid", False), ("Area 7a is invalid.", False), ("Gate status: invalid", False),
])
def test_short_values_need_a_direct_reference(other, expected):
    assert disputed(observed([("Code: 7", "West", 4), (other, "West", 4)])) is expected
