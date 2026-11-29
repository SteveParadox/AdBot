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


def test_invalid_duplicates_and_unknown_kinds_fail_closed():
    evidence, sources = fixtures()
    for claim in ({"kind": "fact", "evidence": ["e1", "e1"]},
                  {"kind": "unknown", "evidence": ["e1"]},
                  {"kind": "conflict", "evidence": ["e1", "e2"]}):
        assessment = assess_claim_confidence(claim, evidence, sources)
        assert assessment["label"] == "insufficient_evidence"
        assert not assessment["supporting_evidence"]
        assert not assessment["conflicting_evidence"]


def test_excerpt_keeps_provenance_but_is_not_support():
    evidence, sources = fixtures()
    result = assess_claim_confidence({"kind": "excerpt", "evidence": ["e1"]}, evidence, sources)
    assert result["cited_evidence"] == ["e1"]
    assert not result["supporting_evidence"]
    assert result["version"] == "evidence-strength-v2"


def test_single_group_inference_is_low_confidence():
    evidence, sources = fixtures()
    result = assess_claim_confidence({"kind": "inference", "evidence": ["e1"]}, evidence, sources)
    assert result["label"] == "low"


def test_freshness_uses_a_single_explicit_reference_instant():
    from datetime import datetime, timezone

    evidence, sources = fixtures()
    sources["s1"]["published_at"] = "2026-11-28T10:00:00+00:00"
    claim = {"kind": "fact", "evidence": ["e1"]}
    fresh = assess_claim_confidence(claim, evidence, sources, freshness="day",
                                    now=datetime(2026, 11, 29, 9, tzinfo=timezone.utc))
    stale = assess_claim_confidence(claim, evidence, sources, freshness="day",
                                    now=datetime(2026, 11, 29, 11, tzinfo=timezone.utc))
    assert fresh["factors"]["publication_freshness"] == "fresh"
    assert stale["factors"]["publication_freshness"] == "stale"
    assert stale["score"] < fresh["score"]


def test_duplicate_claims_keep_citations_and_invalidate_derived_metadata():
    from app.research.synthesis import unique_claims

    first = {"kind": "fact", "text": "The value is 42.", "evidence": ["e1"],
             "confidence": {"label": "low"}, "independent_sources": 1}
    second = {"kind": "fact", "text": "The value is 42.", "evidence": ["e3"]}
    result = unique_claims([first, second])
    assert result == [{"kind": "fact", "text": "The value is 42.", "evidence": ["e1", "e3"]}]
    assert first["evidence"] == ["e1"]
    assert first["confidence"]["label"] == "low"


def test_dedup_preserves_case_and_never_splits_citation_sets():
    from app.research.synthesis import unique_claims

    a = {"kind": "fact", "text": "The rate is 1 MB.", "evidence": ["a", "b", "c"]}
    b = {"kind": "fact", "text": "The rate is 1 Mb.", "evidence": ["d"]}
    c = {"kind": "fact", "text": "The rate is 1 MB.", "evidence": ["d", "e"]}
    assert unique_claims([a, b, c]) == [a, b]


def test_disputes_and_stale_claims_do_not_resolve_gaps():
    from app.research.gaps import GapPlan

    plan = GapPlan("What is the observed value?")
    gap = plan.questions[0]
    gap.status, gap.evidence = "covered", ["e1"]
    for kind, freshness in (("conflict", "fresh"), ("excerpt", "fresh"),
                            ("fact", "stale"), ("fact", "unknown"), ("fact", "mixed")):
        assert plan.unanswered([{"kind": kind, "evidence": ["e1"], "freshness": freshness}]) == [gap]
    assert not plan.unanswered([{"kind": "fact", "evidence": ["e1"], "freshness": "fresh"}])
