"""No outbound traffic. Shared publishers and references weaken corroboration."""

import json

import pytest

from app.research.ranking import Independence, origin_id, supporting_groups
from app.research.retrieval import Response, extract


@pytest.mark.parametrize("first,second,groups", [
    ("A hearing approved the proposed extension to the local trail.",
     "Editorial. A hearing approved the proposed extension to the local trail.", 1),
    ("The branch reached 60 kg during a monitored weekend trial.",
     "The branch reached 60 kg during the monitored weekend trial.", 1),
    ("The branch reached 60 kg during a monitored weekend trial.",
     "The branch reached 90 kg during the monitored weekend trial.", 2),
    ("The branch reached 60 kg during a monitored weekend trial.",
     "The branch did not reach 60 kg during a monitored weekend trial.", 2),
    ("Figures were taken from https://register.org/post/1?utm_campaign=week.",
     "Other findings from the records at https://register.org/post/1.", 1),
    ("Survey data published at https://register.org/.",
     "Further material at https://register.org/.", 2),
    ("Fine arts students received grants.", "The fund supported a fine arts cohort.", 2),
])
def test_short_syndication_and_lineage_signals(first, second, groups):
    evidence = {"a": {"source_id": "a", "quote": first}, "b": {"source_id": "b", "quote": second}}
    sources = {k: {"independence_group": k} for k in evidence}
    assert len(supporting_groups(evidence, evidence, sources)) == groups


def test_canonical_reference_does_not_replace_source_or_disclose_url():
    origin = "https://journal.org/report/2026"
    address = "https://second.org/entry"
    data = f'<html><head><link rel="canonical" href="{origin}"></head><body>Example</body></html>'
    doc = extract(Response(address, data.encode(), "text/html", "utf-8", {}), False)
    assert doc.canonical == address
    assert origin not in json.dumps(doc.metadata)
    assert doc.metadata["declared_origin_digest"] == origin_id(origin)
    sources = {"a": {"id": "a", "url": address, "metadata": doc.metadata}, "b": {"id": "b", "url": origin}}
    for _ in range(2):
        assert Independence().rebuild(sources) == 2
        assert sources["a"]["independence_group"] == sources["b"]["independence_group"]


def test_identity_check_does_not_follow_unsafe_or_credential_links():
    assert origin_id("https://127.0.0.1/account") is None
    assert origin_id("https://provider.org/page?session=opaque") is None
    assert origin_id("https://[invalid") is None
    assert origin_id("javascript:void(0)") is None


def test_later_reference_to_earlier_source_counts_once_in_either_order():
    sources = {"a": {"url": "https://journal.org/paper", "independence_group": "journal.org"},
               "b": {"url": "https://regional.org/article", "independence_group": "regional.org"}}
    evidence = {"a": {"source_id": "a", "quote": "The research team recorded mild rainfall."},
                "b": {"source_id": "b", "quote": "Conditions were wet, according to https://journal.org/paper."}}
    assert len(supporting_groups(("a", "b"), evidence, sources)) == 1
    assert len(supporting_groups(("b", "a"), evidence, sources)) == 1
