"""Frozen transfer probes. Public after the first paired run.

The category labels and literal descriptions test local decisions. The proposed
semantic verdicts below come from a test double and test evidence handling only.
No generative model is evaluated by this module.
"""
from inspect import signature

import pytest

from app.agent.classification import AssessmentBatch, apply_assessments, assessment_payload
from app.agent.directory import _classify
from app.agent.routing import RouteAssessment, assessed_entity, directory_intent, words


# The final field says what the item does without repeating the category.
CASES = [
    ("hygrometers", "hygrometer", "Kova measures relative humidity in the surrounding air."),
    ("ceramic kilns", "ceramic kiln", "Kova fires glazed clay vessels in a temperature-controlled chamber."),
    ("yarn winders", "yarn winder", "Kova rolls loose skeins of wool into compact centre-pull balls."),
    ("kerning tools", "kerning tool", "Kova adjusts spacing between individual letter pairs in a typeface."),
    ("photogrammetry tools", "photogrammetry tool", "Kova reconstructs a 3D surface from overlapping photographs."),
]


@pytest.fixture(params=CASES, ids=[f"novel-{i + 1}" for i in range(len(CASES))])
def sample(request):
    return request.param


def entity(sample):
    category = sample[0]
    objective = f"List all {category}."
    route = directory_intent(objective, {})
    if not route:
        # Supply the literal span through the normal fallback, never a synonym or answer.
        route = assessed_entity(objective, RouteAssessment(exhaustive_inventory=True, entity_phrase=category))
    assert route and words(route.removeprefix("semantic:")) == words(category)
    return route


def observation(description, label=""):
    return {
        "name": "Kova",
        "category": label,
        "topics": [],
        "description": description,
        "quote": f"Kova {label} {description}".replace("  ", " "),
        "href": "https://fixture.invalid/kova",
        "classification": "unknown",
    }


def test_visible_category_label(sample):
    category = sample[0]
    row = observation("Current edition available in two sizes.", category)
    decision, excerpt = _classify(entity(sample), row)
    assert decision == "match"
    assert not excerpt or excerpt in row["quote"]


def test_visible_identity(sample):
    row = observation(f"Kova is a {sample[1]} for use in small workshops.")
    decision, excerpt = _classify(entity(sample), row)
    assert decision == "match"
    assert not excerpt or excerpt in row["quote"]


def test_conflicting_label_cannot_override_denial(sample):
    row = observation(f"Kova is not a {sample[1]}.", sample[0])
    decision, _ = _classify(entity(sample), row)
    assert decision in {"unknown", "excluded"}


def proposed_match(sample, row, *, remove=False):
    payload = assessment_payload(entity(sample), [row])
    excerpts = payload["records"][0]["excerpts"]
    # A sanitizer may choose not to offer a decisive excerpt at all.
    if not excerpts:
        return
    if remove:
        # The original excerpt must still be present at application time.
        row["description"] = row["quote"] = "Kova is on display at the annual exhibition."
    result = AssessmentBatch(records=[{"id": 1, "classification": "match", "evidence": 1}])
    # Main has no second-pass argument. A single row and excerpt means reversing
    # order preserves the same evidence index. This checks acceptance of two
    # concordant simulated verdicts, not independence or real-model quality.
    verification = {"review": result.model_copy(deep=True)} if "review" in signature(apply_assessments).parameters else {}
    apply_assessments([row], payload, result, **verification)


def test_simulated_functional_paraphrase(sample):
    row = observation(sample[2])
    assert not set(words(sample[0])) & set(words(row["description"]))
    proposed_match(sample, row)
    assert row["classification"] == "match"
    assert row["classification_quote"] == sample[2]


def test_simulated_match_cannot_reverse_negation(sample):
    row = observation(f"Kova is not a {sample[1]}.")
    proposed_match(sample, row)
    assert row["classification"] != "match"


def test_simulated_match_must_still_be_observed(sample):
    row = observation(f"Kova is a {sample[1]} for use in small workshops.")
    proposed_match(sample, row, remove=True)
    assert row["classification"] != "match"
