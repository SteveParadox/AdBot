"""Offline regression fixtures for final claim evidence strength."""
from app.research.evidence import assess_claim_confidence
from app.research.ranking import supporting_groups


def fixtures():
    sources = {
        "s1": {"id": "s1", "independence_group": "original", "metadata": {}},
        "s2": {"id": "s2", "independence_group": "original", "metadata": {}},
        "s3": {"id": "s3", "independence_group": "independent", "metadata": {}},
    }
    evidence = {
        "e1": {"id": "e1", "source_id": "s1", "quote": "Observed value is 42.", "kind": "quote"},
        "e2": {"id": "e2", "source_id": "s2", "quote": "Observed value is 42.", "kind": "quote"},
        "e3": {"id": "e3", "source_id": "s3", "quote": "Independent measurement gives 42.", "kind": "quote"},
    }
    return evidence, sources


def test_shared_origin_does_not_inflate_confidence():
    evidence, sources = fixtures()
    claim = {"kind": "fact", "evidence": ["e1", "e2"]}
    result = assess_claim_confidence(claim, evidence, sources)
    assert result["label"] == "low"
    assert result["factors"]["independent_groups"] == 1
    assert result["assessment"] == "heuristic_not_probability"


def test_independent_support_improves_evidence_strength():
    evidence, sources = fixtures()
    single = assess_claim_confidence({"kind": "fact", "evidence": ["e1"]}, evidence, sources)
    multiple = assess_claim_confidence({"kind": "fact", "evidence": ["e1", "e3"]}, evidence, sources)
    assert multiple["label"] == "moderate"
    assert multiple["score"] > single["score"]
    assert multiple["supporting_evidence"] == ["e1", "e3"]
    assert multiple["factors"]["independent_groups"] == len(supporting_groups(
        ["e1", "e3"], evidence, sources))


def test_disputed_and_excerpt_are_not_verified_facts():
    evidence, sources = fixtures()
    conflict = assess_claim_confidence({"kind": "conflict", "evidence": ["e1", "e3"]}, evidence, sources)
    assert conflict["label"] == "disputed"
    assert conflict["supporting_evidence"] == []
    assert conflict["conflicting_evidence"] == ["e1", "e3"]
    assert assess_claim_confidence({"kind": "excerpt", "evidence": ["e1"]}, evidence, sources)["label"] == "unverified"


def test_missing_citation_and_truncated_source_reduce_confidence():
    evidence, sources = fixtures()
    assert assess_claim_confidence({"kind": "fact", "evidence": ["e1", "missing"]}, evidence, sources)["label"] == "insufficient_evidence"
    sources["s3"]["metadata"]["extraction_truncated"] = True
    assert assess_claim_confidence({"kind": "fact", "evidence": ["e1", "e3"]}, evidence, sources)["label"] == "low"
