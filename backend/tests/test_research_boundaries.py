"""Bound both ordinary rates and the sections of multi-fact citations."""

import pytest

from app.research.contracts import Mode
from app.research.evidence import claim_supported
from app.research.integrity import numerical_support
from test_research_graph import research


@pytest.mark.parametrize("claim,observed,accepted", [
    ("Hera packs 40 crates.", "Hera packs 40 crates per week.", False),
    ("Hera packs 40 crates a week.", "Hera packs 40 crates per week.", True),
    ("Hera packs 40 crates each week.", "Hera packs 40 crates weekly.", True),
    ("Hera packs 40 crates a day.", "Hera packs 40 crates a year.", False),
    ("Hera packs 40 crates.", "Hera packs 40 crates per shipment.", False),
    ("Hera packs 40 crates per shipment.", "Hera packs 40 crates per truck.", False),
    ("Hera packs 40 crates.", "A weekly estimate confirms Hera packs 40 crates.", True),
    ("Hera packed 40 crates.", "Hera packed 40 crates during an annual inspection.", True),
    ("Oak costs €35.", "Oak costs €35 every other month.", False),
    ("Oak costs €35.", "Oak costs €35, billed monthly.", False),
    ("Oak costs €35 a month.", "Oak costs €35, billed monthly.", True),
    ("Oak costs €35.", "Oak costs roughly EUR 35.", False),
    ("Oak costs roughly €35.", "Oak costs around EUR 35.", True),
    ("Hera employs 25 workers.", "Hera employs fewer than 25 workers.", False),
    ("Hera employs under 25 workers.", "Hera employs fewer than 25 workers.", True),
    ("Hera employs at least 25 workers.", "Hera employs no fewer than 25 workers.", True),
    ("Opal grew by €250.", "The records show Opal grew to €250.", False),
    ("Opal grew to €250.", "The records show Opal grew by €250.", False),
    ("Opal grew by €250.", "The records show Opal grew by EUR 250.", True),
])
def test_qualifications_survive_numerical_normalization(claim, observed, accepted):
    assert numerical_support(claim, [observed]) is accepted
    assert claim_supported("fact", claim, [observed]) is accepted


@pytest.mark.parametrize("claim,observed", [
    ("The festival opens this month.", "The festival opens next month."),
    ("The festival is open.", "The festival is no longer open."),
    ("The festival is open.", "The festival was open."),
    ("Dove is approved.", "Dove is approved pending review."),
    ("Dove is licensed.", "Dove was licensed."),
    ("Dove is licensed.", "Dove is licensed subject to its next inspection."),
    ("Dove earned 7 medals.", "The press reported Dove lost 7 medals at the event."),
])
def test_unproven_current_status_or_swapped_predicate(claim, observed):
    assert not claim_supported("fact", claim, [observed])


def test_supporting_multiple_facts_does_not_credit_a_third_unrelated_reference():
    engine = research("The market is busy.", "The archive is open.", "All gates are red.", mode=Mode.QUICK)
    engine.claims = [{"kind": "fact", "text": "The market is busy. The archive is open.",
                      "evidence": ["0", "1", "2"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "complete"
    assert engine.claims[0]["evidence"] == ["0", "1"]
    assert engine.evidence_graph["claims"][0]["evidence"] == ["0", "1"]
    assert engine.metrics["context_only_citations"] == 1


def test_both_sources_must_support_a_full_claim_before_fact_check_completion():
    engine = research("The market is busy.", "The archive is open.", "All gates are red.")
    engine.claims = [{"kind": "fact", "text": "The market is busy. The archive is open.",
                      "evidence": ["0", "1", "2"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert engine.claims[0]["evidence"] == ["0", "1"]
    assert not engine.claims[0]["independent_sources"]
