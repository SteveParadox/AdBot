"""Attribution must hold in the objective, proposed answer and observation."""

import pytest

from app.research.coverage import coverage_gaps
from test_factual_obligations import fixture
from test_table_grounding import covered, observed


def answers(field, text, *, quote=None, heading="Dawn Ridge"):
    criteria = [f"What is the {name} of Dawn Ridge?" for name in field.split("+")]
    claims, refs = fixture(quote or text)
    refs["0"].update(extraction_method="rendered_dom", heading=heading)
    claims[0]["text"] = text
    return not coverage_gaps(criteria[0], criteria[1:], claims, refs)


@pytest.mark.parametrize("other", [
    "Dawn Ridge Deluxe", "Ridge Dawn", "Dawn Mini Ridge", "Dawn Ridge 2",
    "cover for Dawn Ridge", "Dawn Ridge (retired)",
])
@pytest.mark.parametrize("field,pattern", [
    ("price", "{} costs €49."), ("price", "{} is priced at €49."),
    ("price", "The price of {} is €49."), ("price", "{} is free."),
    ("price", "{}’s price is €49."), ("price", "{} price: €49."),
    ("weight", "The weight of {} is 2 kg."), ("weight", "{} weighs 2 kg."),
    ("height", "{} is 55 cm tall."), ("width", "{} has a width of 2 m."),
])
def test_full_name_in_each_statement_is_authoritative(field, pattern, other):
    correct = pattern.format("Dawn Ridge")
    wrong = pattern.format(other)
    assert answers(field, correct)
    assert not answers(field, wrong)
    assert not answers(field, wrong, quote=correct)
    assert not answers(field, correct, quote=wrong)


@pytest.mark.parametrize("column", [True, False])
@pytest.mark.parametrize("subject,value,expected", [
    ("Maple Beacon", "28 cm", True), ("Maple Beacon", "28 kg", False),
    ("Beacon Maple", "28 cm", False), ("Maple Beacon 2", "28 cm", False),
])
def test_table_has_its_own_name_and_property_axis(column, subject, value, expected):
    if column:
        row = dict(observed(subject, value, owner=""), table_header="Height")
    else:
        row = dict(observed("Height", value, owner=subject), source_title=subject)
    assert covered("What is the height of Maple Beacon?", row) is expected


@pytest.mark.parametrize("text", ["Price: €28 per month.", "Dawn Ridge costs €28 a month.",
                                  "Dawn Ridge's monthly price is €28."])
def test_equivalent_frequency_is_bound_to_the_amount(text):
    assert answers("monthly price", text)
    assert not answers("annual price", text)
    assert not answers("monthly price", text, quote="Dawn Ridge costs €28 per year.")


@pytest.mark.parametrize("field,text", [
    ("monthly price", "Dawn Ridge costs €28."), ("monthly price", "Dawn Ridge costs €28 per month billed annually."),
    ("price", "Dawn Ridge's setup price is €15."), ("price", "Dawn Ridge Max: price €15."),
    ("weight", "The weight of Dawn Ridge is 3 m."), ("weight", "Weight: 3 m."),
    ("width", "Dawn Ridge is 8 m long."), ("length", "The length of Dawn Ridge is 2 kg."),
    ("weight", "Dawn Ridge weighs 50 kg if fully loaded."),
])
def test_no_transfer_from_unrelated_scope_or_dimension(field, text):
    assert not answers(field, text)


def test_shared_owner_for_direct_conjoined_predicates_only():
    assert answers("price+weight", "The Dawn Ridge costs £17 and weighs 2 kg.")
    assert answers("price+weight", "Dawn Ridge weighs 2 kg and costs £17.")
    assert not answers("price+weight", "Dawn Ridge costs £17 and Dawn Ridge Ultra weighs 2 kg.")
    assert not answers("price+weight", "Dawn Ridge costs £17 and may weigh 2 kg.")
    assert not answers("price+weight", "Dawn Ridge Ultra costs £17 and weighs 2 kg.")
    assert not answers("price", "Dawn Ridge costs £17 and costs £18.")


def test_heading_can_introduce_an_unnamed_field_but_cannot_override_one():
    assert answers("weight", "Weight: 3 kg.")
    assert not answers("weight", "Weight: 3 kg.", heading="Dawn Ridge Deluxe")
    assert not answers("weight", "Weight: 3 kg.", heading="Ridge Dawn")
    assert not answers("price", "Price: €37.", heading="Dawn Ridge Deluxe")
    assert not answers("price", "The price of Dawn Ridge Deluxe is €37.")
