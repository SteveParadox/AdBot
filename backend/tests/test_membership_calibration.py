"""Structural guards for typed catalog evidence independent of the topic."""
import pytest

from app.agent.evidence_roles import label_needs_review


@pytest.mark.parametrize("description", [
    "Records rainfall and sends a daily forecast.",
    "Office chair that automatically adjusts back support.",
    "Handbook for use with underwater cameras.",
    "See whether this could be an underwater camera.",
    "New version available in three colors. Does not work underwater.",
])
def test_typed_category_cannot_override_an_independent_predicate(description):
    assert label_needs_review(description, "underwater cameras")


@pytest.mark.parametrize("description", ["", "Comes in five sizes.", "Underwater cameras", "Latest version available!"])
def test_presentation_and_empty_descriptions_do_not_compete_with_the_category(description):
    assert not label_needs_review(description, "underwater cameras")
