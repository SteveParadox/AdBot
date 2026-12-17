"""Exercise independent vetoes even against uniformly positive model verdicts."""

import pytest

from app.agent.claim_review import Assertion, analyze
from app.research.contracts import Mode
from app.research.graph import Observations, subject_supported
from test_research_graph import research


@pytest.mark.parametrize("claim,quote", [
    ("The terminal is approved.", "The terminal is under consideration."),
    ("Access is available in Denmark.", "Access is available except in Denmark."),
    ("Meridian opened in Pune.", "Meridian opened in Delhi and relocated to Pune."),
    ("Meridian opened in Pune.", "Meridian opened in Delhi. Pune is its next location."),
    ("The winter center is licensed.", "The winter center might be licensed if its inspection passes."),
    ("The winter center is licensed.", "Is the winter center licensed?"),
    ("The project is funded. Entry is free.", "The project is funded."),
    ("Falcon serves districts in Toledo.", "Falcon serves counties in Toledo."),
])
def test_factual_claim_requires_the_actual_statement(claim, quote):
    assert not subject_supported(claim, [quote])
    assert analyze([Assertion(1, claim, ("a",))], {"a": quote}, ())[0].problem == "unsupported_detail"
    engine = research(quote, mode=Mode.QUICK)
    engine.claims = [{"kind": "fact", "text": claim, "evidence": ["0"]}]
    engine.audit_final_claims()
    assert not engine.claims
    assert engine.result_quality == "partial"


def test_combined_facts_keep_every_required_passage():
    engine = research("The terminal is approved.", "Entry is free.", mode=Mode.QUICK)
    engine.claims = [{"kind": "fact", "text": "The terminal is approved. Entry is free.", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "complete"
    assert engine.claims[0]["evidence"] == ["0", "1"]
    assert engine.claims[0]["independent_sources"] == 0  # neither has the full claim


def test_contextual_citation_cannot_hide_unverified_clause():
    engine = research("Entry is free.", "The permit is valid.", mode=Mode.QUICK)
    engine.claims = [{"kind": "fact", "text": "Entry is free. All forms are approved.", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert not engine.claims


def test_time_or_location_mismatch_does_not_create_conflict():
    disputed = "In 2024 Tern reported 18 kg in Porto."
    observations = {"a": {"quote": disputed}, "b": {"quote": "Tern reported 16 kg in Porto in 2024."},
                    "c": {"quote": "Tern reported 33 kg in Porto in 2023."},
                    "d": {"quote": "Tern reported 34 kg in Lisbon in 2024."},
                    "e": {"quote": "Tern reported 30 kg in Porto before 2024."}}
    assert Observations(observations).contrary(disputed) == {"b": "different_value"}


@pytest.mark.parametrize("negative", ["The permit isn't valid.", "The permit isn’t valid.", "The permit is invalid."])
def test_contracted_opposition_is_found_outside_the_cited_set(negative):
    engine = research("The permit is valid.", "A valid permit was presented.", negative)
    engine.claims = [{"kind": "fact", "text": "The permit is valid.", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert all(claim["kind"] == "excerpt" for claim in engine.claims)
    assert engine.evidence_graph["conflicts"] == [{"evidence": ["0", "1", "2"], "reason": "opposite_polarity"}]
