"""A unit rate cannot silently become a scalar or lose its denominator."""

import pytest

from app.research.coverage import coverage_gaps
from app.research.integrity import numerical_support, quantities, rate_periods
from test_factual_obligations import fixture


def answered(field, actor, quotation):
    return not coverage_gaps(f"What is the {field} of {actor}?", [], *fixture(quotation))


@pytest.mark.parametrize("field,form", [
    ("weight", "Amber Stand weighs 3 kg{}."), ("height", "The height of Amber Stand is 9 m{}."),
    ("width", "Amber Stand is 15 cm{} wide."), ("depth", "Amber Stand's depth is 80 cm{}."),
    ("length", "Amber Stand has a length of 55 cm{}."),
])
def test_single_dimension_requires_absolute_units(field, form):
    assert answered(field, "Amber Stand", form.format(""))
    for denominator in ("/s", " per day", "/year"):
        assert not answered(field, "Amber Stand", form.format(denominator))


@pytest.mark.parametrize("actor", [
    "Ice", "Ice Flyer Mark E", "Star Deck 3", "C++ Primer", ".NET Essentials", "Wing 5.2 Plus", "A.B. Scope",
])
def test_cycle_precedes_a_full_subject_even_with_model_digits(actor):
    quotation = f"The monthly price of {actor} is €18."
    assert rate_periods(quotation) == {"month"}
    assert ("EUR/month", 18) in quantities(quotation)
    assert answered("monthly price", actor, quotation)
    assert not answered("annual price", actor, quotation)
    contradictory = f"The monthly price of {actor} is €18 per year."
    assert rate_periods(contradictory) == {"month", "year"}
    assert not answered("annual price", actor, contradictory)
    assert not answered("monthly price", actor, contradictory)
    assert not answered("price", actor, contradictory)
    assert not numerical_support(f"{actor} costs €18 per year.", [contradictory])


@pytest.mark.parametrize("quotation", [
    "According to the monthly price of Silver Line, the fee is €18.",
    "The weekly study of Lake Town says the renewal price is €18.",
    "The monthly price of Snow Fleet is uncertain. The reserve fee is €18.",
    "The monthly price of Silver Line. The reserve fee is €18.",
    "A monthly cost survey of Frozen Isles found the entry fee is €18.",
])
def test_do_not_move_a_cycle_from_a_neighboring_subject(quotation):
    assert not rate_periods(quotation)
    assert ("EUR", 18) in quantities(quotation)
