"""Cross-domain parsing, subject intent, and attribution across complete clauses."""

import pytest

from app.agent.membership_signals import read


@pytest.mark.parametrize("follow_up", [
    ". Who can help?",
    "? Which organizations qualify?",
    "! Which ones can I book?",
    "; who runs them?",
])
def test_new_sentence_is_not_a_relative_clause(follow_up):
    item = {"description": "An adult swim class in the town pool.",
            "objective": "Find swimming lessons for adults" + follow_up}
    reading = read(item, "swimming lessons for adults")
    assert reading.audience == "adults"
    assert not reading.requirement
    assert not reading.features["scope_gap"]


@pytest.mark.parametrize("relative", ["that", "which", "who"])
def test_in_sentence_relative_clause_remains_a_constraint(relative):
    item = {"description": "Local restoration work.",
            "objective": f"Find restorers {relative} work on stained glass. Which ones are nearby?"}
    reading = read(item, "restorers")
    assert reading.requirement == "work on stained glass"
    assert reading.features["scope_gap"]


def test_subject_inside_another_word_cannot_capture_the_qualifier():
    item = {"description": "Sweeping, shelving and inventory.",
            "objective": "For workshops for adults, find shops that provide safety training."}
    reading = read(item, "shops")
    assert not reading.audience
    assert reading.requirement == "provide safety training"


def test_standalone_for_phrase_keeps_its_recipient():
    item = {"description": "Holiday classes.",
            "objective": "Find swimming lessons. For toddlers only."}
    reading = read(item, "swimming lessons")
    assert reading.audience == "toddlers only"
    assert reading.features["scope_gap"]
