"""Directory and structured policy must agree on ambiguous references."""

import pytest

from app.agent.classification import (AssessmentBatch, apply_assessments, assessment_payload, direct_assessment,
                                      identity_signals)


@pytest.mark.parametrize("description", [
    "This is not a garden cart. This is a garden cart.",
    "This is a garden cart. This is not a garden cart.",
    "This is not a garden cart.\nA garden cart.",
    "This is not a garden cart. Oriel is a garden cart.",
    "This is a garden cart. A kitchen blender.",
    "This is a garden cart. It is not one.",
    "This is a garden cart. It isn’t.",
    "This is a garden cart. It isn't.",
    "This is a garden cart. It isn\u00e2\u20ac\u2122t.",
    "This is a garden cart, but it is a kitchen blender.",
    "I maintain an archive about a competitor. It is a garden cart.",
    "I maintain an archive about a competitor. It is not a garden cart.",
])
def test_directory_claims_are_bound_to_the_record_in_either_order(description):
    row = {"name": "Oriel", "category": "", "description": description, "quote": "Oriel\n" + description}
    assert direct_assessment("semantic:garden carts", row) == ("unknown", None)


@pytest.mark.parametrize("description, expected", [
    ("This is a garden cart.", "match"),
    ("This is not a garden cart.", "excluded"),
    ("Compare a bicycle. Oriel is a garden cart.", "match"),
    ("Oriel is a garden cart. It is a garden cart.", "match"),
])
def test_unambiguous_named_and_same_polarity_assertions_still_qualify(description, expected):
    row = {"name": "Oriel", "category": "", "description": description, "quote": "Oriel\n" + description}
    assert direct_assessment("semantic:garden carts", row)[0] == expected


@pytest.mark.parametrize("description, competing, ambiguous", [
    ("This is a waterproof jacket.", True, False),
    ("I maintain an archive about a competitor. It is a garden cart.", False, True),
    ("This is a waterproof jacket. This is a garden cart.", True, True),
])
def test_competing_identity_is_distinct_from_an_unresolved_reference(description, competing, ambiguous):
    row = {"name": "Oriel", "category": "", "description": description, "quote": "Oriel\n" + description}
    assert identity_signals(row, "garden carts")[2:] == (competing, ambiguous)


@pytest.mark.parametrize("description, verdict, admitted", [
    ("This is a waterproof jacket.", "match", False),
    ("This is a waterproof jacket.", "excluded", True),
    ("This is not a garden cart. This is a garden cart.", "excluded", False),
    ("I maintain an archive about a competitor. It is a garden cart.", "match", False),
    ("I maintain an archive about a competitor. It is not a garden cart.", "excluded", False),
    ("A training video for first-time garden cart owners.", "match", False),
    ("Carries soil between garden beds on two wooden wheels.", "match", True),
])
def test_semantic_agreement_does_not_override_record_evidence(description, verdict, admitted):
    row = {"name": "Oriel", "category": "", "description": description, "quote": "Oriel\n" + description,
           "classification": "unknown"}
    payload = assessment_payload("semantic:garden carts", [row])
    decision = AssessmentBatch(records=[{"id": 1, "classification": verdict, "evidence": 1}])
    assert apply_assessments([row], payload, decision, review=decision.model_copy(deep=True)) == int(admitted)
