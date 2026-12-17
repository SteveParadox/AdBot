"""A source introduction ends before the subject of a measured predicate."""

import pytest

from app.research.evidence import claim_supported
from app.research.integrity import numerical_support, rate_periods


@pytest.mark.parametrize("observation", [
    "In a weekly bulletin Sable costs £30.",
    "According to an annual digest Sable costs £30.",
    "From our monthly index Sable costs £30.",
    "In the monthly forecast Sable costs £30.",
])
def test_introductory_source_phrase_cannot_determine_a_price_period(observation):
    assert not rate_periods(observation)
    assert numerical_support("Sable costs £30.", [observation])
    assert claim_supported("fact", "Sable costs £30.", [observation])
    for period in ("month", "week", "year"):
        assert not claim_supported("fact", "Sable costs £30 per " + period + ".", [observation])


@pytest.mark.parametrize("price", [
    "The monthly storage fee for Sable costs £30.",
    "The monthly Sable Package costs £30.",
    "A monthly Sable plan totals £30.",
])
def test_the_measurement_can_have_a_compound_subject(price):
    assert rate_periods(price) == {"month"}
    assert numerical_support("Sable costs £30 per month.", [price])
    assert not numerical_support("Sable costs £30.", [price])
