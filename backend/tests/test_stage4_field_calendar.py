"""A prior/next explicit date can conflict only within its observed event scope."""
import pytest

from app.agent.claim_review import _Counterevidence, challenge
from app.agent.research import capture_evidence, ranked_chunks
from app.agent.review_protocol import Assertion
from app.research.integrity import adjacent_field_conflict


def disputed(target, other=None, **scope):
    passage = {"heading": "Lincoln House", "url": "https://archive.invalid/record", "step_id": 101,
               "extraction_method": "rendered_dom"}
    rows = {"e": {**passage, "id": "e", "quote": target}}
    if other is not None:
        rows["o"] = {**passage, **scope, "id": "o", "quote": other}
    quotes = tuple((key, row["quote"]) for key, row in rows.items())
    return bool(challenge([(1, target)], _Counterevidence(quotes, rows, [Assertion(1, target, ("e",))])))


@pytest.mark.parametrize(("a", "b"), [
    ("Inspection date: 2024-11-03", "Previous inspection: 2025-01-01"),
    ("Issue date: 2024-11-03", "Previous issue: 2025-01-01"),
    ("Transfer date: 2024-02-29", "NEXT transfer date: 2024-02-28"),
    ("Date of publication: 2028-12-01", "Prior publication: 2028-12-22"),
    ("Current renewal date: 2044-02-29", "Subsequent renewal: 2043-12-31"),
    ("Date of the evaluation: 2000-02-29", "Date of the preceding evaluation: 2000-03-01"),
    ("Previous visit date: 2029-03-15", "Next visit date: 2029-02-15"),
    ("Transfer date: 2024-03-03", "Following transfer: 2024-02-07"),
    ("REVIEW DATE: 2024-03-01", "Next-review: 2024-02-29"),
    ("Inspection date: 29 February 2024", "Previous inspection: 2025-01-01"),
    ("Release date: February 29, 2024", "Next release: 28 Feb 2024"),
    ("Visit date: 3 Mar. 2024", "Previous visit: Mar 4 2024"),
    ("Date of registration: 2026-08-31", "Prior registration: Sept. 1, 2026"),
])
def test_same_event_requires_a_consistent_literal_order_and_its_own_scope(a, b):
    for target, other in ((a, b), (b, a)):
        assert adjacent_field_conflict(target, other)
        assert disputed(target, other)
        for scope in ({"heading": "Shelby Square"}, {"url": "https://archive.invalid/different"},
                      {"step_id": 102}, {"extraction_method": "json_ld"}):
            assert not disputed(target, other, **scope)


@pytest.mark.parametrize(("a", "b"), [
    ("Release date: 2024-02-29", "Previous release: 2024-02-28"),
    ("Issue date: 2024-03-01", "Next issue: 2024-03-02"),
    ("Renewal date: 2044-02-29", "Previous renewal: 2044-02-29"),
    ("Purchase date: 2024-11-03", "Previous inspection: 2025-01-01"),
    ("Annual review date: 2018-06-01", "Previous review: 2019-02-01"),
    ("Date of phase 1: 2028-04-01", "Previous phase 2: 2028-08-01"),
    ("Service date: 2025-01-02", "Previous service: 14"),
    ("Entry number: 2025-03-02", "Previous entry number: 2025-06-05"),
    ("Verification date: 2024-03-03", "Explanation: previous verification in March 2025"),
    ("Event date: 2024-02-29", "Review meeting: 2024-02-30"),
    ("Completion date: March 4, 2024", "Previous completion: 2024-03-01"),
    ("Release date: 29 Feb 2024", "Next release: April 30, 2024"),
    ("Issue date: 2024-02-10", "Previous issue: March 2024"),
    ("Report date: 2024-02-10", "Previous report: 03/08/2024"),
])
def test_positive_controls_do_not_impose_recency_or_invent_scope(a, b):
    assert not adjacent_field_conflict(a, b)
    assert not disputed(a, b)


@pytest.mark.parametrize("value", ("2023-02-29", "1900-02-29", "2026-13-01", "2027-04-31", "0000-01-01",
                                   "February 29, 2025", "31 April 2024", "00 Dec. 2025"))
def test_impossible_primary_calendar_date_is_invalid_even_without_a_companion(value):
    assert disputed("Event date: " + value)
    assert disputed("Date: " + value)
    assert not disputed("Document code: " + value)


def test_many_invalid_citations_cannot_inflate_the_bounded_finding():
    rows = {str(i): {"heading": "Lincoln House", "url": "https://archive.invalid/record",
                     "step_id": 101, "extraction_method": "rendered_dom", "quote": f"Phase {i} date: 2023-02-29"}
            for i in range(10)}
    claim = Assertion(1, rows["0"]["quote"], tuple(rows))
    quotes = tuple((key, row["quote"]) for key, row in rows.items())
    findings = challenge([(1, claim.text)], _Counterevidence(quotes, rows, [claim]))
    assert 1 <= len(findings[0].evidence) <= 4


def test_evidence_capture_keeps_the_date_dispute_and_does_not_verify_it():
    title = "Lincoln House"
    objective = "What is the date of publication of Lincoln House?"
    target, warning = "Date of publication: 2028-12-01", "Prior publication: 2028-12-22"
    page = {"url": "https://archive.invalid/record", "title": title,
            "research_chunks": ranked_chunks([{"heading": title, "quote": text}
                                               for text in (target, warning)], objective, title)}
    rows = []
    assert capture_evidence(page, rows, 101, [], [objective]) == 2
    assert {row["quote"] for row in rows} == {target, warning}
    assert all(row["verification_status"] == "candidate" for row in rows)
