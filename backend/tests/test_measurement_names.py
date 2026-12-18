"""Ordered subject checks use the same spelling in objectives, prose and table axes."""

import pytest

from app.research.coverage import coverage_gaps
from app.research.requirements import facets, ordered_subject
from test_factual_obligations import fixture
from test_table_grounding import covered, observed


def supported(objective, text):
    return not coverage_gaps(objective, [], *fixture(text))


@pytest.mark.parametrize("actor,adjacent", [
    ("Cloud+", "Cloud"), ("DB#", "DB"), ("C++", "C+"), (".NET Monitor", "NET Monitor"),
    ("ASP.NET", "ASP NET"), ("U.S. Robotics", "U.S. Robotics Prime"), ("A.B.", "AB"),
    ("Frost Lab", "Frost Labs"), ("X-17", "X 17"), ("Wire 2.1", "Wire 2.10"),
    ("Stone 9", "Stone"), ("M&N", "M N"), ("Comet (Light)", "Comet"),
])
def test_spelling_survives_normalization_without_unapproved_aliases(actor, adjacent):
    for name, other in ((actor, adjacent), (adjacent, actor)):
        goal = f"What is the price of {name}?"
        assert ordered_subject(name) != ordered_subject(other)
        for subject, expected in ((name, True), (other, False)):
            for pattern in ("{} costs €43.", "The price of {} is €43.", "{}'s price is €43."):
                assert supported(goal, pattern.format(subject)) is expected
            vertical = dict(observed("Price", "€43", owner=subject), source_title=subject)
            horizontal = dict(observed(subject, "€43", owner=""), table_header="Price")
            assert covered(goal, vertical) is expected
            assert covered(goal, horizontal) is expected


@pytest.mark.parametrize("determiner", ["the", "my", "your", "our", "their", "a", "an"])
def test_one_leading_determiner_can_introduce_a_subject(determiner):
    goal = f"Provide the cost of {determiner} Ocean device."
    requirement, = facets(goal)
    assert requirement.subject_order == ("ocean", "device")
    assert ordered_subject(determiner + " my Ocean device") == ("my", "ocean", "device")
    assert supported(goal, "The Ocean device costs €28.")
    assert not supported(goal, "The Ocean device Mini costs €28.")


def test_abbreviation_cannot_consume_the_next_requirement():
    first, second = facets("Provide the price of A.B. Provide the weight of Omega.")
    assert first.subject_order == ordered_subject("A.B.")
    assert second.subject_order == ("omega",)


def test_numbers_in_the_owner_do_not_authorize_any_other_arithmetic():
    goal = "Open the booklet then give the price of the Vista 3."
    assert supported(goal, "The Vista 3 costs $60.")
    assert not supported(goal, "The Vista 2 costs $60.")
    assert not supported(goal, "The Vista 3 costs $60 for 3 packages.")
    assert not supported(goal, "The Vista 3 costs $60 or $70.")
    assert not supported(goal, "The Vista costs $60 for 3 packages.")


def test_only_parallel_dimensions_can_share_a_copula():
    goal = "Provide the width and depth of the North chest."
    assert supported(goal, "The North chest is 38 cm wide and 14 cm deep.")
    assert supported(goal, "The North chest is 14 cm deep and 38 cm wide.")
    assert not supported(goal, "The North chest is 38 cm wide and 14 cm long.")
    assert not supported(goal, "The North chest is 38 cm wide and 14 kg deep.")
    assert not supported(goal, "The North chest is 38 cm wide and may be 14 cm deep.")
    assert not supported(goal, "The North chest is 38 cm wide and the South chest is 14 cm deep.")


@pytest.mark.parametrize("field", ["elevation", "altitude"])
def test_vertical_location_requires_compatible_linear_units(field):
    goal = f"What is the {field} of Birch Pass?"
    assert supported(goal, f"The {field} of Birch Pass is 450 m.")
    assert not supported(goal, f"The {field} of Birch Pass is 450 kg.")
    assert not supported(goal, f"The {field} of Birch Pass is €450.")


def test_presentation_words_cannot_change_the_quantity_owner():
    assert supported("What is the mass of a Sun disk?", "The measured mass of the Sun disk is 7 kg.")
    assert not supported("What is the mass of a Sun disk?", "The measured mass of the Sun disk Pro is 7 kg.")
    assert supported("Return the rate of the Hill plan.", "The Hill plan rate is 8 percent.")
    assert not supported("Return the rate of the Hill plan.", "The Hill plan delivery rate is 8 percent.")
