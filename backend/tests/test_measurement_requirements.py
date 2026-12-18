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


def covers(text, quote):
    check = {"met": True, "criterion": text, "evidence_ids": ["a"]}
    return not question_gaps(
        {"objective": text, "success_criteria": [text]}, [check],
        [{"id": "a", "url": "https://store.example", "quote": quote}],
        [{"text": quote, "evidence_ids": ["a"]}],
    )


@pytest.mark.parametrize("lead", [
    "I need to know", "I'd like to know", "Please tell me", "I would like to know",
    "I want to know", "Could you tell me", "I’d like to find out",
])
@pytest.mark.parametrize("determiner", ["our", "my", "the"])
def test_personal_requests_keep_the_named_fact_and_do_not_authorize_a_different_one(lead, determiner):
    task = f"{lead} the weight of {determiner} Larch stand."
    assert covers(task, "The Larch stand weighs 5 kg.")
    assert not covers(task, "The Larch stand costs €57.")
    assert not covers(task, "The Larch stand XL weighs 9 kg.")


@pytest.mark.parametrize("request_text,valid,unrelated", [
    ("opening days", "opens on weekends", "opens at 08:45"),
    ("opening time", "opens at noon", "opens on Saturdays"),
    ("closing time", "closes at 21:30", "closes on Friday"),
    ("launch date", "launched on 15 July 2024", "launched in 2024"),
    ("launch date", "launched on 2024-02-29", "launched on 2023-02-29"),
    ("launch month", "launched in October", "launched in 2023"),
    ("launch year", "launched in 1983", "launched in August"),
])
def test_factual_timing_has_the_requested_precision(request_text, valid, unrelated):
    task = f"Provide the {request_text} of the Union line."
    assert covers(task, f"The Union line {valid}.")
    assert not covers(task, f"The Union line {unrelated}.")
