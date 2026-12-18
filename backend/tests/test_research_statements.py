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


@pytest.mark.parametrize("claim,observations", [
    ("The trains are open and seats are free.", ["The trains are open.", "Rail staff confirmed the trains are open."]),
    ("Falcon provides discounts to pensioners.", ["Falcon provides discounts to teenagers living in town."]),
    ("Alec won.", ["Team Alec lost."]),
    ("The bridge is closed.", ["According to the city, the bridge is open."]),
])
def test_one_shared_name_or_clause_cannot_validate_a_changed_predicate(claim, observations):
    assert not subject_supported(claim, observations)


def test_independent_clauses_can_use_two_sources():
    assert subject_supported("The trains are open and seats are free.", ["Today the trains are open.", "All seats are free."])


@pytest.mark.parametrize("kind", ["fact", "inference", "recommendation"])
def test_label_cannot_launder_an_unsupported_status(kind):
    from app.research.contracts import Claim, Verification
    from app.research.evidence import verified_claims

    engine = research("Crane is under consideration.", "The Crane inspection is pending.", mode=Mode.QUICK)
    candidate = Claim(kind=kind, text="Crane is approved.", evidence=["0", "1"])
    optimistic = Verification(checks=[{"claim": 0, "status": "supported", "evidence": ["0", "1"]}])
    assert not verified_claims([candidate], optimistic, engine.evidence, engine.sources)
    engine.claims = [candidate.model_dump()]
    engine.audit_final_claims()
    assert not engine.claims and engine.result_quality == "partial"


def test_grounded_advice_can_use_an_imperative():
    from app.research.evidence import claim_supported

    assert claim_supported("recommendation", "Inspect the bridge before travelling.",
                           ["Daily bridge inspection before travelling is recommended."])


@pytest.mark.parametrize("kind,text", [("fiction", "They are not eligible."), ("excerpt", "eligible"),
                                        ("fact", ""), (None, "They are not eligible.")])
def test_restored_unknown_labels_or_selective_excerpts_cannot_be_published(kind, text):
    engine = research("They are not eligible.", mode=Mode.QUICK)
    engine.claims = [{"kind": kind, "text": text, "evidence": ["0"]}]
    engine.audit_final_claims()
    assert not engine.claims and engine.result_quality == "partial"


@pytest.mark.parametrize("field", ["location", "content_hash", "source_url", "published_at", "retrieved_at"])
def test_deleting_fields_does_not_downgrade_content_addressed_provenance(field):
    from app.research.checkpoint import freeze
    from app.research.evidence import quote_record, valid_reference

    worker = research("They are not eligible.")
    source = worker.sources["0"]
    source.update(title="Registry", retrieved_at=100, published_at=None, content_hash="digest",
                  query="eligibility", metadata={})
    row = quote_record(source, "They are not eligible.", "normalized-text:block-1:sentence-1")
    worker.evidence = {row["id"]: row}
    assert research(saved=freeze(worker)).resumed
    row.pop(field)
    assert not valid_reference(row["id"], worker.evidence, worker.sources)
    assert not research(saved=freeze(worker)).resumed
