"""Answer fields retain actors and explicit rate qualifiers across paraphrases."""

import pytest

from app.agent.answer_scope import question_gaps
from app.research.integrity import rate_periods
from app.research.requirements import facets, terms


@pytest.mark.parametrize("text", [
    "Confirm the price and weight of the Alum canister.",
    "Open the listing, then report the price and weight of an Alum canister.",
    "Inspect the product and give me the price and weight of Alum canister.",
    "Return the Alum canister's price and weight.",
    "What are the Alum canister’s price and weight?",
    "Show the price and weight of Alum canister and then save the page.",
])
def test_connected_properties_share_subject(text):
    items = facets(text)
    assert len(items) == 2
    assert [item.predicate for item in items] == [terms("price"), terms("weight")]
    assert all(item.subject_order == ("alum", "canister") for item in items)


@pytest.mark.parametrize("text,attribute", [
    ("How much does a Violet vase cost?", "cost"),
    ("How much does the Violet vase weigh?", "weight"),
    ("How wide is the Violet vase?", "width"),
    ("How tall is a Violet vase?", "height"),
    ("What is the price of a Violet vase?", "price"),
    ("Tell me the Violet vase's weight.", "weight"),
])
def test_measurement_question_keeps_name_order(text, attribute):
    item, = facets(text)
    assert item.subject_order == ("violet", "vase")
    assert item.predicate == terms(attribute)


@pytest.mark.parametrize("text", [
    "What is the price per month of the Jade plan?",
    "What is the cost of the Jade plan per month?",
    "What is the monthly price of the Jade plan?",
    "Return the Jade plan's price per month.",
    "How much does the Jade plan cost per month?",
])
def test_period_is_a_price_qualifier_not_an_event_or_subject(text):
    item, = facets(text)
    assert item.subject_order == ("jade", "plan")
    assert item.subject == terms("Jade plan")
    assert not item.temporal
    assert rate_periods(" ".join(item.predicate)) == {"month"}


@pytest.mark.parametrize("text", [
    "Open the catalog and select the last tab.",
    "Set the filter to exact match.",
    "Review the form and click the authorized button.",
    "Return to the earlier view.",
    "Give me a comprehensive list of instruments.",
    "Show the cart for this order.",
])
def test_general_actions_are_not_properties(text):
    assert not question_gaps({"objective": text}, [], [], [])
