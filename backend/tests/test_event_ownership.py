"""Event evidence binds an owner and a time in the same assertion."""
import pytest

from app.research.coverage import answers_time, coverage_gaps, facet_hits, passages
from app.research.requirements import facets
from test_factual_obligations import fixture


@pytest.mark.parametrize("qualifier", ["cancelled", "canceled", "postponed", "provisional", "approximate"])
def test_withdrawn_or_approximate_time_cannot_confirm_a_clock(qualifier):
    question = "What time does Gold Hall open?"
    claims, rows = fixture(f"Gold Hall opens at 09:00 ({qualifier}).")
    assert not answers_time(question, claims)
    assert not facet_hits(facets(question)[0], passages(rows))


@pytest.mark.parametrize("question,valid,other", [
    ("Give the opening time of Birch Centre.", "Birch Centre opens at 09:30.",
     "The shop opposite Birch Centre opens at 09:30."),
    ("State the closing time of Birch Centre.", "Birch Centre closes at 18:00.",
     "Birch Centre's kiosk closes at 18:00."),
    ("What time does the Harbor Street station open?", "Harbor Street station opens at 6 am.",
     "Harbor Street station car park opens at 6 am."),
    ("When did Blue Farm open?", "In 1997 Blue Farm opened.", "In 1997 Farm Blue opened."),
    ("What year did Milton School close?", "Milton School closed in 2016.",
     "The old Milton School campus closed in 2016."),
    ("Provide the opening days of the town square.", "The town square is open on Fridays.",
     "The office within the town square is open on Fridays."),
    ("Show the launch date of the Lark survey.", "The Lark survey launched on 7 May 2019.",
     "The Lark survey bulletin launched on 7 May 2019."),
    ("Give the opening time of Birch Centre.", "Birch Centre opens at 09:30.",
     "Birch Centre welcomes visitors and a café opens at 09:30."),
    ("What time does North Museum close?", "North Museum closes at 22:00.",
     "North Museum closes on Friday and the library closes at 22:00."),
    ("What time does North Museum close?", "North Museum closes at 22:00.",
     "North Museum opens at 10:00 and its restaurant closes at 22:00."),
])
def test_event_ownership_on_both_sides_of_the_citation(question, valid, other):
    claims, rows = fixture(valid, other)
    assert not coverage_gaps(question, [], claims[:1], rows)
    assert answers_time(question, claims[:1])
    assert not answers_time(question, claims[1:])
    assert facet_hits(facets(question)[0], passages(rows)) == {"0"}
    for claim, evidence in ((1, 1), (1, 0), (0, 1)):
        proposal = dict(claims[claim], evidence_ids=[str(evidence)])
        assert coverage_gaps(question, [], [proposal], rows) == ["event_time"]


@pytest.mark.parametrize("uncertain", [
    "may close", "might close", "could close", "will possibly close",
    "is expected to close", "plans to close", "will probably close",
])
def test_an_estimate_does_not_verify_a_confirmed_time(uncertain):
    question = "What time does the Eagle Hall close?"
    claims, rows = fixture("Eagle Hall closes at 17:00.", f"Eagle Hall {uncertain} at 17:00.")
    assert facet_hits(facets(question)[0], passages(rows)) == {"0"}
    assert not coverage_gaps(question, [], claims[:1], rows)
    for claim, evidence in ((1, 1), (1, 0), (0, 1)):
        proposal = dict(claims[claim], evidence_ids=[str(evidence)])
        assert coverage_gaps(question, [], [proposal], rows) == ["event_time"]


@pytest.mark.parametrize("question,answer", [
    ("When will Gold Hall open?", "Gold Hall opens when the inspection ends."),
    ("When was Gold Hall built?", "Gold Hall was built on 8 May 1985."),
    ("When did Gold Hall open?", "On 9 May 1985, Gold Hall opened."),
    ("What time does Gold Hall open?", "The opening time of Gold Hall is 11:30."),
    ("What time does Gold Hall close?", "Gold Hall opens at 09:00 and closes at 17:00."),
    ("What time does Gold Hall close?", "The café opens at 09:00 and Gold Hall closes at 17:00."),
    ("What time does Gold Hall open?", "Gold Hall opens at 09:00 and closes at 17:00."),
    ("When did Gold Hall reopen?", "Gold Hall reopened in May following repairs."),
    ("Give the opening days of Gold Hall.", "Gold Hall is open on Monday and Saturday."),
    ("What time does May Hall open?", "May Hall opens at 10:00."),
])
def test_asserted_event_with_precision_or_shared_subject(question, answer):
    claims, rows = fixture(answer)
    assert not coverage_gaps(question, [], claims, rows)


@pytest.mark.parametrize("heading,quote,expected", [
    ("Opal Park", "Opening time: 07:00", True),
    ("Opal Park visitor centre", "Opening time: 07:00", False),
    ("Opal Park", "Café opening time: 07:00", False),
    ("Opal Park", "Opening time: café opens at 07:00", False),
])
def test_only_the_matching_rendered_property_owner_can_supply_context(heading, quote, expected):
    claims, rows = fixture(quote)
    rows["0"].update(heading=heading, extraction_method="rendered_dom")
    assert (not coverage_gaps("Give the opening time of Opal Park.", [], claims, rows)) is expected


@pytest.mark.parametrize("statement", [
    "Birch Centre opening notice was posted at 7 am.",
    "Birch Centre opening time may be 7 am.",
    "Birch Centre opens next door to a restaurant serving breakfast at 7 am.",
    "Birch Centre opens at 7 am if staff arrive.",
    "Birch Centre opens at the suggested hour of 7 am.",
    "Birch Centre offices open at 8 am and close at 7 am.",
    "Birch Centre stores open at 8 am and close at 7 am.",
    "The opening time of Birch Centre is possibly 7 am.",
])
def test_an_event_noun_or_a_conditional_time_cannot_lend_its_clock_to_the_owner(statement):
    claims, rows = fixture(statement)
    assert coverage_gaps("Give the opening time of Birch Centre.", [], claims, rows) == ["event_time"]


@pytest.mark.parametrize("statement", [
    "Birch Centre stores open at 8 am and close at 7 pm.",
    "Birch Centre contains a kiosk that opens at 8 am and closes at 7 pm.",
])
def test_an_earlier_noun_or_unrelated_verb_cannot_supply_a_missing_subject(statement):
    claims, rows = fixture(statement)
    assert coverage_gaps("Give the closing time of Birch Centre.", [], claims, rows) == ["event_time"]


def test_a_place_and_date_can_both_qualify_the_event():
    claims, rows = fixture("The agency was founded in Rotterdam on 1 January 1994.")
    assert not coverage_gaps("When and where was the agency founded?", [], claims, rows)


@pytest.mark.parametrize("question,answer", [
    ("What time does Birch Centre open?", "Birch Centre opens at 9 am, though this may change."),
    ("What time does Birch Centre open?", "Birch Centre opens at shops selling goods at 9 am."),
    ("What time does Birch Centre open?", "Birch Centre opened at 9 am."),
    ("When did Birch Centre open?", "In 2002 Birch Centre opening notice was delivered."),
    ("When did Birch Centre open?", "Birch Centre will open in 2032."),
    ("When will Birch Centre open?", "Birch Centre opened in 1995."),
    ("Give the official opening time of Birch Centre.", "The Birch Centre car park official opening time is 09:00."),
    ("Give the official opening time of Birch Centre.", "The official opening time of Birch Centre Annex is 09:00."),
])
def test_qualified_and_historical_events_keep_their_own_obligations(question, answer):
    claims, rows = fixture(answer)
    assert coverage_gaps(question, [], claims, rows) == ["event_time"]


@pytest.mark.parametrize("answer", [
    "Birch Centre official opening time is 09:00.",
    "The official opening time of Birch Centre is 09:00.",
])
def test_a_multiword_property_can_be_owned_in_either_order(answer):
    claims, rows = fixture(answer)
    assert not coverage_gaps("Give the official opening time of Birch Centre.", [], claims, rows)


@pytest.mark.parametrize("verb,past", [
    ("begin", "began"), ("run", "ran"), ("meet", "met"), ("leave", "left"),
    ("rise", "rose"), ("end", "ended"),
])
def test_past_questions_can_use_the_irregular_preterite_without_changing_owner(verb, past):
    question = f"When did the Oak collective {verb}?"
    claims, rows = fixture(f"The Oak collective {past} on 3 April 2018.",
                           f"The Oak collective committee {past} on 3 April 2018.")
    assert not coverage_gaps(question, [], claims[:1], rows)
    assert coverage_gaps(question, [], claims[1:], rows) == ["event_time"]


@pytest.mark.parametrize("question,statement", [
    ("What time does Birch Centre open?", "Birch Centre opens on Fridays, its shop opens at 8 am."),
    ("What time does Birch Centre open?", "Birch Centre opens on Fridays for afternoon tours at 2 pm."),
    ("What time does Birch Centre open?", "Birch Centre opens on Fridays. Its café opens at 9 am."),
    ("Give the launch date of New Delta.", "New Delta launched in 2014 with celebrations on 4 April 2017."),
])
def test_precision_cannot_be_borrowed_from_a_more_detailed_time_elsewhere(question, statement):
    claims, rows = fixture(statement)
    assert coverage_gaps(question, [], claims, rows) == ["event_time"]


@pytest.mark.parametrize("question,statement", [
    ("What time does Birch Centre open?", "Birch Centre opens on Fridays at 8 am."),
    ("Give the launch date of New Delta.", "New Delta launched on Monday, 4 April 2016."),
    ("Give the launch date of New Delta.", "New Delta launched on 2016-04-04 at 9 am."),
])
def test_a_contiguous_calendar_expression_can_combine_date_day_and_time(question, statement):
    claims, rows = fixture(statement)
    assert not coverage_gaps(question, [], claims, rows)


@pytest.mark.parametrize("value,expected", [
    ("1975", True), ("8 March 1975", True), ("1975 (North Meadow)", False),
    ("1975 or 1980", False), ("1975 for the annex", False),
])
def test_calendar_field_cannot_inherit_another_actors_date(value, expected):
    from app.research.event_scope import _field

    facet, = facets("When was Clear Grove opened?")
    assert _field("Clear Grove", "opened", value, facet) is expected
