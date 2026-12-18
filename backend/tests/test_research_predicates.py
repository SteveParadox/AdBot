"""Regressions for optimistic generation and verification on unrelated objectives."""

import pytest

from app.agent.research import capture_evidence, matching_fields, ranked_chunks
from app.agent.routing import factual_question, select_route, title_lookup
from app.research.coverage import coverage_gaps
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
    ("Is Lumen Tower open for tours?", "Lumen Tower is closed for tours.", True),
    ("Is Lumen Tower open?", "Lumen Tower is publishing an open letter.", False),
    ("Is Lumen Tower open?", "Lumen Tower is an open air museum.", False),
    ("Is Lumen Tower open?", "Lumen Tower is not currently open.", True),
    ("Is Lumen Tower open?", "Lumen Tower remains closed.", True),
])
def test_only_the_requested_field_or_relation_can_answer(objective, statement, accepted):
    claims, observed = fixture(statement)
    assert (not coverage_gaps(objective, [], claims, observed)) is accepted
