"""Can the actions of an unrelated speaker supply missing support?"""
import pytest

from app.agent.membership import evaluate
from app.agent.offline_nli import COUNTER, RERANKER


class WeakEvidence:
    """Fixed full-text opinions with strong topic but weak role evidence."""

    def __init__(self, description, *, fragment=.001, strength=.1):
        self.description = description
        self.fragment = fragment
        self.strength = strength
        self.calls = []
        self.relations = iter(((.1, .1, .8), (.1, .1, .8), (.05, .75, .2), (.05, .8, .15)))
        self.usage = {"unavailable": 0}

    def score(self, left, right, asset=None):
        self.calls.append((left, right))
        if asset == COUNTER:
            return next(self.relations)
        if asset == RERANKER:
            return -8.
        return self.strength if left == self.description else self.fragment


def assess(text, **settings):
    row = dict(id="r", name="Two Arches", subject="needlework classes",
               objective="Find needlework classes.", description=text)
    model = WeakEvidence(text, **settings)
    decision, = evaluate([row], model=model)
    assert len(model.calls) <= 8
    assert all(text in pair for pair in model.calls[:6])
    return decision, model.calls


@pytest.mark.parametrize("aside", [
    "The local board appointed Two Arches for the annual programme.",
    "A retired judge spoke about Two Arches at last night's meeting.",
    "Several members of the community voted for Two Arches last autumn.",
    "The chamber of commerce recognised Two Arches during its inaugural dinner.",
    "A copy of the ballot for Two Arches went to every household in town.",
])
@pytest.mark.parametrize("start", (True, False))
def test_unrelated_actors_cannot_bolster_an_unconfirmed_role(aside, start):
    activity = "Classes on stitching."
    first, _ = assess(activity)
    assert first["prediction"] != "match"
    text = " ".join((aside, activity) if start else (activity, aside))
    decision, _ = assess(text)
    assert decision["prediction"] == "unknown" and not decision["evidence"]


@pytest.mark.parametrize("claim", [
    "Two Arches runs community sessions for adults at its own workshop.",
    "The local board appointed Two Arches to teach at the community hall.",
    "The local board appointed Two Arches for the annual programme of classes.",
    "Two Arches and its students visit the craft hall on Thursday afternoons.",
    "The local board recognised Two Arches, which teaches at the workshop.",
    "The lamps in our premises are designed and manufactured by Two Arches.",
    "An outside consultant chose the most suitable fabric for our sessions.",
])
def test_title_actor_beneficiary_and_relative_clauses_keep_the_full_review(claim):
    text = claim + " Classes on stitching."
    result, calls = assess(text)
    assert result["prediction"] == "match" and result["evidence"] == text
    assert len(calls) == 6


def test_strong_evidence_and_rich_independent_claims_still_use_one_review():
    aside = "Over the years, many others have voted for Two Arches. "
    for statement, strength in [
        ("Classes on stitching.", .95),
        ("Our weekly classes cover decorative needle techniques for bags, cushions, shoes and garments.", .1),
    ]:
        text = aside + statement
        result, calls = assess(text, strength=strength)
        assert result["prediction"] == "match" and result["evidence"] == text
        assert len(calls) == 6
