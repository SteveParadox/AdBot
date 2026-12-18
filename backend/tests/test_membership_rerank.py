"""The supplemental ranking check cannot displace a required evidence check."""
import math
from types import SimpleNamespace

import pytest

from app.agent import membership, membership_rerank, offline_nli


SUBJECT = "voltage regulators"
DESCRIPTION = "This circuit provides a stable electrical output across changing input levels and loads."


class Scores:
    def __init__(self, first=.15, rank=3.5):
        self.first = first
        self.rank = rank
        self.calls = []
        self.usage = {"unavailable": 0}

    def score(self, left, right, asset=None):
        self.calls.append((left, right, asset))
        if asset == offline_nli.RERANKER:
            if self.rank is None:
                raise offline_nli.Unavailable("Budget spent")
            return self.rank
        if asset == offline_nli.COUNTER:
            return .9 - self.first, self.first, .1
        return self.first


def assess(model, **changes):
    row = {"id": "record", "name": "Pulse", "subject": SUBJECT, "description": DESCRIPTION, **changes}
    result, = membership.evaluate([row], model=model)
    return result


def test_only_the_request_and_full_observed_description_enter_the_ranker():
    model = Scores()
    result = assess(model, tags=["extra words"])
    assert result == {"id": "record", "prediction": "match", "method": "reranked_entailment",
                      "evidence": DESCRIPTION}
    assert len(model.calls) == 7
    assert model.calls[-1] == (f"Find {SUBJECT}.", DESCRIPTION, offline_nli.RERANKER)
    assert all(call[2] != offline_nli.RERANKER for call in model.calls[:-1])


@pytest.mark.parametrize("first,decision", [(.02, "nonmatch"), (.8, "match")])
def test_high_relevance_cannot_supply_missing_identity_or_displace_success(first, decision):
    model = Scores(first, 80.)
    assert assess(model)["prediction"] == decision
    assert len(model.calls) == 6


def test_low_relative_score_retains_the_original_decision():
    model = Scores(rank=-3.)
    assert assess(model)["prediction"] == "nonmatch"
    assert len(model.calls) == 7


@pytest.mark.parametrize("invalid", [None, True, math.inf, -math.inf, math.nan, (.2, .7, .1)])
def test_unavailable_or_malformed_rank_abstains_and_does_not_retry(invalid):
    model = Scores(rank=invalid)
    result = assess(model)
    assert result["prediction"] == "unknown" and result["method"] == "unavailable"
    assert len(model.calls) == 7 and model.usage["unavailable"] == 1


@pytest.mark.parametrize("field", ["denial", "limited_claim", "missing_recipient", "detail_offering"])
def test_explicit_objections_are_never_overridden_by_relevance(field):
    model = Scores()
    review = membership.prepare({"subject": SUBJECT, "description": DESCRIPTION})
    features, _, _ = membership.signals(model, review)
    features[field] = 1.
    probes = membership_rerank.Probes(model)
    assert not membership_rerank.corroborates(probes, review, features, (.5, .2, .3), "match", False)
    assert len(model.calls) == 6


def test_scoped_or_uncertain_or_repeated_lexical_evidence_stays_with_primary_review():
    model = Scores()
    review = membership.prepare({"subject": SUBJECT, "description": DESCRIPTION})
    features, _, _ = membership.signals(model, review)
    probes = membership_rerank.Probes(model)
    assert not membership_rerank.corroborates(probes, review, features, (.5, .2, .3), "unknown", False)
    assert not membership_rerank.corroborates(probes, review, features, (.1, .55, .35), "match", False)
    shared = SimpleNamespace(subject=SUBJECT, evidence=SUBJECT.upper() + " as an incidental reference")
    assert not membership_rerank.corroborates(probes, shared, features, (.5, .2, .3), "match", False)
    assert len(model.calls) == 6


def test_budget_counts_reused_queries_and_exhaustion_prevents_an_extra_question():
    model = Scores()
    review = membership.prepare({"subject": SUBJECT, "description": DESCRIPTION})
    probes = membership_rerank.Probes(model)
    features, _, _ = membership.signals(probes, review)
    for _ in range(2):
        probes.score("A", "B")
    assert not membership_rerank.corroborates(probes, review, features, (.5, .2, .3), "match", False)
    with pytest.raises(offline_nli.Unavailable):
        probes.score("A", "B")
    assert len(model.calls) == 8


@pytest.mark.parametrize("fields", [
    {"operation": "exact_tag", "tags": ["voltage regulators"], "requested_label": SUBJECT},
    {"operation": "exact_label", "label": "Regulators", "requested_label": SUBJECT},
    {"description": "Replacement switches for voltage regulators."},
    {"description": "Does not include any voltage regulators."},
    {"description": "", "label": "Power supplies"},
    {"truncated": True},
])
def test_shortcut_and_literal_paths_do_not_call_the_ranker(fields):
    model = Scores()
    assess(model, **fields)
    assert all(call[2] != offline_nli.RERANKER for call in model.calls)
