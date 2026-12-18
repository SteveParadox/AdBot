"""Observed fields and prose must agree about the same actor and quantity."""

from decimal import Decimal

import pytest

from app.research.coverage import coverage_gaps
from app.research.graph import Observations
from app.research.measurement_frame import field_measurement
from test_factual_obligations import fixture


def conflict(text, *, owner="West Valley Art Pavilion", field="Price", unit="EUR", amount="45.50"):
    measurement = field_measurement(owner, field, (unit, Decimal(amount)))
    return Observations({"a": {"quote": text}}).contrary_measurement(measurement)


@pytest.mark.parametrize("form", [
    "has a price of €61", "has a cost of €61", "currently has a price of €61",
    "has a current price of €61", "has a price of 61 EUR", "has a price of €61.00",
])
def test_observed_amount_conflicts_with_an_independently_attributed_property(form):
    text = f"The West Valley Art Pavilion {form}."
    assert not coverage_gaps("What is the price of West Valley Art Pavilion?", [], *fixture(text))
    assert conflict(text) == {"a": "different_value"}
    assert not conflict(text, amount="61")
    assert not conflict(text, unit="GBP")
    assert not conflict(text, owner="West Valley Art")


@pytest.mark.parametrize("form", [
    "had a price of €61", "has a monthly price of €61", "has a price of €61 per year",
    "has a price of €61 for members", "has a delivery price of €61",
    "has a discount of €61", "may have a price of €61", "has a price of 61 kg",
])
def test_do_not_infer_a_matching_price_from_another_role_or_scope(form):
    assert not conflict(f"The West Valley Art Pavilion {form}.")


def test_denial_only_disputes_that_exact_amount():
    text = "The West Valley Art Pavilion does not have a price of €45.50."
    assert conflict(text) == {"a": "opposite_polarity"}
    assert not conflict(text, amount="61")


def test_same_physical_dimension_and_exact_metric_scale():
    text = "Thistle has a height of 2 m."
    assert conflict(text, owner="Thistle", field="Height", unit="cm", amount="180")
    assert not conflict(text, owner="Thistle", field="Height", unit="cm", amount="200")
    assert not conflict(text, owner="Thistle", field="Length", unit="cm", amount="180")


@pytest.mark.parametrize("actor,other", [
    ("Vale 2", "Vale 3"), ("Alto 2.1", "Alto 2.10"), ("Pine-5", "Pine 5"),
    ("Alta+", "Alta"), ("C# Course", "C Course"), (".NET Library", "NET Library"),
    ("A.B. Truck", "A.C. Truck"), ("R&D", "R D"), ("Light-Beam", "Light Beam"),
])
def test_disagreements_bind_the_entire_identifier(actor, other):
    for clause in ("costs €61.", "has a price of €61.", "is priced at €61."):
        excerpt = f"{actor} {clause}"
        records = Observations({"a": {"quote": excerpt}})
        assert conflict(excerpt, owner=actor) == {"a": "different_value"}
        assert not conflict(excerpt, owner=other)
        assert not conflict(excerpt, owner=actor, amount="61")
        assert records.contrary(f"The price of {actor} is €22.")
        assert not records.contrary(f"{other} {clause.replace('61', '22')}")


@pytest.mark.parametrize("sentence", [
    "The shipping price of Vale 2 is €61.", "Vale 2 costs €61 for 3 years.",
    "Vale 2 costs €61 in 2025.", "In 2025 Vale 2 costs €61.", "Vale 2 costs €61 per month.",
    "The cover for Vale 2 costs €61.", "Vale 2 costs €61 or €75.", "Vale 2 saves €61.",
])
def test_only_bound_identifier_digits_can_precede_the_measured_value(sentence):
    assert not conflict(sentence, owner="Vale 2")


@pytest.mark.parametrize("actor", ["Amber 2024", "Amber 2024 Plus", "Amber (2024)"])
@pytest.mark.parametrize("form", ["{} costs €61.", "The price of {} is €61.", "{} has a price of €61."])
def test_literal_edition_year_can_bind_a_field_in_both_directions(actor, form):
    quote = form.format(actor)
    assert conflict(quote, owner=actor) == {"a": "different_value"}
    assert not conflict(quote, owner=actor, amount="61")
    assert not conflict(quote, owner=actor.replace("2024", "2025"))
    assert not conflict(quote, owner="Amber")
    amount = field_measurement(actor, "Price", ("EUR", Decimal("45.50")))
    index = Observations({"a": {"quote": "Price €45.50"}}, field_measurement=lambda _: amount)
    assert index.contrary(quote) == {"a": "different_value"}


@pytest.mark.parametrize("quotation", [
    "In 2024 Amber costs €61.", "During 2024, Amber costs €61.",
    "Amber in 2024 costs €61.", "Amber costs €61 in 2024.", "Amber costs €61 for 2024.",
    "Amber costs €61 on 2024-04-30.", "Amber 2024 costs €61 in 2025.",
])
def test_explicit_temporal_context_cannot_become_a_product_edition(quotation):
    assert not conflict(quotation, owner="Amber 2024")
    assert not conflict(quotation, owner="Amber")


def test_additional_literal_identity_preserves_the_original_period_check():
    index = Observations({"a": {"quote": "Amber 2024 costs €61."}})
    assert index.contrary("Amber costs €45 in 2024.")
    assert not index.contrary("Amber costs €45 in 2025.")
    assert not index.contrary("Amber costs €45.")
