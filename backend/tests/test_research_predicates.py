"""Regressions for optimistic generation and verification on unrelated objectives."""

import pytest

from app.agent.research import capture_evidence, matching_fields, ranked_chunks
from app.agent.routing import factual_question, select_route, title_lookup
from app.research.coverage import coverage_gaps
from app.research.graph import Observations
from app.research.statements import subject_supported
from test_factual_obligations import fixture


@pytest.mark.parametrize("question", [
    "Why did Lumen Tower close?",
    "Does Mica Labs own Juniper Capital?",
    "Did Mica Labs sell Juniper Capital?",
    "Describe Lumen Tower and Mica Labs.",
    "Explain the physics of diffraction.",
    "Summarise Fen Museum.",
])
def test_direct_factual_queries_require_a_research_verdict(question):
    assert select_route(question, {}).name == "informational"
    assert not title_lookup(question)
    assert select_route(question, {"output_format": "csv"}).name == "configured_extraction"
    assert select_route(question, {}, has_dataset=True).name == "configured_extraction"


@pytest.mark.parametrize("objective", [
    "Does the festival have parking? Then register for tickets.",
    "Describe the building and submit the form.",
    "Explain what is in the draft and send it.",
    "Why did the building close? Delete the entry.",
    "Do not continue.",
])
def test_evidence_routing_does_not_relax_action_boundaries(objective):
    assert not factual_question(objective)


def test_verb_and_field_can_differ_in_tense_on_a_rendered_page():
    objective = "When did Cedar Junction reopen?"
    title = "Cedar Junction"
    chunks = ranked_chunks([{"heading": title, "quote": "Reopened: 1982"}], objective, title)
    page = {"url": "https://city.example/", "research_chunks": chunks, "title": title}
    store = []
    assert capture_evidence(page, store, 2, [], [objective]) == 1
    assert matching_fields(store, objective) == store
    assert store[0]["verification_status"] == "candidate"


@pytest.mark.parametrize("phrase,value,covered", [
    ("Inspection date", "2024-09-10", True),
    ("Repair date", "2026-04-13", False),
    ("Inspection year", "2020", False),
    ("Competing Company inspection date", "2024-09-10", False),
])
def test_calendar_label_precision_is_distinct_from_a_competing_entity(phrase, value, covered):
    claims, rows = fixture(f"{phrase}: {value}")
    rows["0"].update(extraction_method="rendered_dom", heading="Pine Hall")
    assert (not coverage_gaps("What is the inspection date of Pine Hall?", [], claims, rows)) is covered


@pytest.mark.parametrize("objective,statement,accepted", [
    ("How many floors does Ivory Tower have?", "In 2022 the Ivory Tower manual described its floors.", False),
    ("How many floors does Ivory Tower have?", "Ivory Tower has 12 floors.", True),
    ("How many floors does Ivory Tower have?", "Ivory Tower has floors linked by 3 elevators.", False),
    ("How many floors does Ivory Tower have?", "Ivory Tower's 6 elevators connect all floors.", False),
    ("How many floors does Ivory Tower have?", "Ivory Tower has 22 office floors.", True),
    ("What is the course price at Vera?", "The course price at Vera excludes a $20 deposit.", False),
    ("What is the price of the Skye course?", "The Skye course price list was published in 2018.", False),
    ("What is the price of the Skye course?", "The price of the Skye course is €89.", True),
    ("When did Juniper Market close?", "The 2004 almanac says Juniper Market closed.", False),
    ("When did Juniper Market close?", "Juniper Market closed with admission at $7.50.", False),
    ("When did Juniper Market close?", "Juniper Market was expected to close in 2017.", False),
    ("When did Juniper Market close?", "In 2017 Juniper Market closed to customers.", True),
    ("When did Juniper Market close?", "Juniper Market closed in October 2017.", True),
    ("What year did Juniper Market close?", "Juniper Market closed on a Friday morning.", False),
    ("What year did Juniper Market close?", "Juniper Market might have closed in 2018.", False),
    ("What year did Juniper Market close?", "Juniper Market closed in 2018.", True),
    ("What are the opening days of Juniper Market?", "Juniper Market is open on Tuesdays.", True),
    ("Which day did Juniper Market close?", "Juniper Market closed in 2018.", False),
    ("Is Lumen Tower open for tours?", "Lumen Tower is closed for tours.", True),
    ("Is Lumen Tower open?", "Lumen Tower is publishing an open letter.", False),
    ("Is Lumen Tower open?", "Lumen Tower is an open air museum.", False),
    ("Is Lumen Tower open?", "Lumen Tower is not currently open.", True),
    ("Is Lumen Tower open?", "Lumen Tower remains closed.", True),
])
def test_only_the_requested_field_or_relation_can_answer(objective, statement, accepted):
    claims, observed = fixture(statement)
    assert (not coverage_gaps(objective, [], claims, observed)) is accepted


@pytest.mark.parametrize("claim,other,conflict", [
    ("The price of a blue seal is €9.", "The price of a blue seal equals €11.", True),
    ("The price of a blue seal is €9.", "The price of a white seal equals €11.", False),
    ("The finish of Garnet Tower is deep green.", "The finish of Garnet Tower is light grey.", True),
    ("The pass is available to students.", "The pass is currently unavailable to students.", True),
    ("The pass is available to students.", "The pass is currently unavailable to teachers.", False),
    ("The pool is open to guests.", "The pool is closed to guests.", True),
    ("The pool is open to guests.", "The pool is not currently open to guests.", True),
    ("A receipt is required for every visit.", "A receipt is not required for any visit.", True),
])
def test_a_dispute_need_not_repeat_every_word_but_keeps_its_own_scope(claim, other, conflict):
    index = Observations({"direct": {"quote": claim}, "other": {"quote": other}})
    assert set(index.contrary(claim)) == ({"other"} if conflict else set())


@pytest.mark.parametrize("claim,source", [
    ("The finish of Garnet Tower is mostly light grey.", "The finish of Garnet Tower is mostly deep green."),
    ("The finish of Garnet Tower is light grey.", "The finish of Garnet Tower is undisclosed."),
    ("The museum offers free admission.", "The museum charges an admission fee."),
    ("The park is open to guests.", "The park publishes a handbook for guests."),
    ("The park is open to guests.", "The park issues an open letter to guests."),
    ("Silver owns Copper.", "It is false that Silver owns Copper."),
])
def test_a_wrong_assertion_cannot_survive_as_a_fact_in_a_partial_answer(claim, source):
    assert not subject_supported(claim, [source])


@pytest.mark.parametrize("source,supported", [
    ("The registrar describes Aeron as licensed in Canada.", True),
    ("An index in Canada lists Aeron as licensed.", True),
    ("An index in Canada lists Aeron as unlicensed.", False),
    ("An index in Canada lists Brynn as licensed.", False),
    ("An index in Canada mentions Aeron as licensed equipment.", False),
])
def test_scoped_status_preserves_explicit_reporting_verbs(source, supported):
    assert subject_supported("Aeron is licensed in Canada.", [source]) is supported


def test_corroboration_keeps_the_answer_amount_distinct_from_the_shared_year():
    question = "What is the price of the Gable pass? Cite two independent sources."
    claims, observed = fixture("The price of the Gable pass is €9 in 2020.",
                               "In 2020 the price of the Gable pass is €11.")
    assert coverage_gaps(question, [], claims, observed) == ["corroboration"]


def test_each_side_of_a_comparison_must_be_in_the_answer_even_if_both_are_in_the_source():
    question = "Compare Brook and Granite on performance."
    _, observed = fixture("Brook has excellent performance.", "Granite is efficient with good performance.")
    claim = {"text": "Brook has excellent performance. Granite is efficient.", "evidence_ids": ["0", "1"]}
    assert coverage_gaps(question, [], [claim], observed) == ["comparison_scope"]
