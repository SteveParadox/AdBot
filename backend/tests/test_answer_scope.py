"""Necessary scope and distinct citation checks independent of model verdicts."""

import pytest

from app.agent.answer_scope import answers_question, count_facts
from app.agent.cardinality import quantity_request
from app.agent.routing import requested_operation


@pytest.mark.parametrize("question", [
    "Find two facts about Hanwell Museum.",
    "What are two facts about Hanwell Museum?",
    "Give me 2 details about Hanwell Museum.",
    "List 2 facts about Hanwell Museum.",
])
def test_factual_requests_are_not_inventory_quotas(question):
    assert quantity_request(question) == {"minimum": 2, "maximum": None, "unit": "claims"}
    assert requested_operation(question) is None
    assert requested_operation("Find two suppliers.") == "enumeration"
    assert quantity_request("Find two suppliers.") == {"minimum": 2, "maximum": None}


def test_distinct_facts_need_distinct_supported_assertions():
    question = "Find two facts about Hanwell Museum."
    first, second = "Hanwell Museum has an archive.", "Hanwell Museum offers tours."
    evidence = [
        dict(id="a", step_id=1, quote=first),
        dict(id="b", step_id=2, quote=first.upper()),
        dict(id="c", step_id=1, quote=second),
        dict(id="d", step_id=3, quote="Byrne Museum hosts a workshop."),
        dict(id="e", step_id=None, quote="Hanwell Museum has a new lobby."),
    ]
    claims = [dict(text=e["quote"], evidence_ids=[e["id"]]) for e in evidence]
    claims[1]["text"] = "An archive is at Hanwell Museum."
    ids = set("abcde")
    assert count_facts(question, claims, evidence, ids) == 2
    assert count_facts(question, claims, evidence, ids - {"c"}) == 1
    assert count_facts(question, claims, evidence + [evidence[2]], ids) == 0
    claims[0]["evidence_ids"].append("c")
    assert count_facts(question, claims[:1], evidence, ids) == 1
    assert count_facts(question, claims[:1], evidence, ids - {"a"}) == 0
    evidence[0]["quote"] += " " + second
    claims[2]["evidence_ids"] = ["a"]
    assert count_facts(question, claims, evidence, ids) == 2


@pytest.mark.parametrize(("objective", "claim", "valid"), [
    ("When will Eagle Depot open?", "Eagle Depot opens at 8 am.", True),
    ("When will Eagle Depot open?", "Eagle Depot closes on Mondays.", False),
    ("When will Eagle Depot open?", "Central Depot opens at 8 am.", False),
    ("When will Eagle Depot open?", "Eagle Depot has artwork. Central Depot opens on Tuesdays.", False),
    ("When will Eagle Depot open?", "Eagle Depot opens when the inspection ends.", True),
    ("Find the opening day of Eagle Depot.", "Eagle Depot opens after construction.", False),
    ("Find the opening day of Eagle Depot.", "Eagle Depot opens on Sundays.", True),
    ("What time does Eagle Depot close?", "Eagle Depot closes at midnight.", True),
    ("What time does Eagle Depot close?", "Eagle Depot opens at midnight.", False),
    ("What is the name of the depot?", "Eagle Depot.", True),
])
def test_time_answers_bind_the_entity_to_the_requested_event(objective, claim, valid):
    assert answers_question(objective, [{"text": claim}]) is valid
