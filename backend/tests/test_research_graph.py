"""Deterministic claim and search decisions, without provider or network access."""

import asyncio
import time
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from app.research.checkpoint import freeze, policy_stamp
from app.research.contracts import Mode, Plan, Question, Summary, Verification, budget_for
from app.research.evidence import quote_record, valid_reference
from app.research.gaps import Coverage, GapPlan
from app.research.integrity import numerical_support, quoted_support
from app.research.ranking import Independence
from app.research.search import Hit, rank_hits
from app.research.service import Research


def research(*quotes, mode=Mode.FACT_CHECK, **kwargs):
    gate = asyncio.Event()
    gate.set()

    async def emit(*args, **kwargs):
        pass

    engine = Research(
        "offline",
        Question(question="Verify measured battery capacity", mode=mode),
        mode,
        "fact_check",
        budget_for(mode),
        time.monotonic() + 60,
        [],
        emit,
        gate,
        model=object(),
        **kwargs,
    )
    for i, quote in enumerate(quotes):
        key = str(i)
        host = f"source{i}.org"
        engine.sources[key] = {"id": key, "independence_group": host, "url": f"https://{host}/"}
        engine.evidence[key] = {"id": key, "source_id": key, "quote": quote, "kind": "quote", "published_at": None}
    return engine


CAPACITY = "Cedar battery capacity is 12 kWh."
LAB = "Engineers measured 12 kWh in the new Cedar battery."
DISAGREEMENT = "Cedar battery capacity is 19 kWh."
RELEASE = "A lab test of the Cedar battery found a capacity of 12 kWh in a controlled setting."
PDF = '{"cells":["Cedar","8","12"], "first_row":["Name","Revenue","Cost"]}'


@pytest.mark.parametrize(
    "quotes,expected",
    [
        ((CAPACITY, LAB), "complete"),
        ((CAPACITY, "A general battery article about Maple."), "partial"),
        ((CAPACITY, LAB, DISAGREEMENT), "partial"),
        ((RELEASE, "Release from ABC news. " + RELEASE), "partial"),
    ],
    ids=["independent", "unrelated", "conflicting", "syndicated"],
)
def test_paired_fact_check(quotes, expected):
    engine = research(*quotes)
    engine.claims = [{"text": CAPACITY, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == expected


@pytest.mark.parametrize(
    "claim,quotes,expected",
    [
        ("Cedar costs €15.", ["Cedar costs €10.", "Maple costs €15."], False),
        ("Cedar costs €15 and Maple costs €10.", ["Cedar costs €10.", "Maple costs €15."], False),
        ("Cedar costs €10 and Maple costs €15.", ["Cedar costs €10.", "Maple costs €15."], True),
        ("Cedar revenue was 12.", [PDF], False),
        ("Cedar revenue was 8.", [PDF], True),
    ],
    ids=["cross-entity", "swapped", "matched", "wrong-column", "matched-column"],
)
def test_paired_numerical_attribution(claim, quotes, expected):
    assert numerical_support(claim, quotes) is expected


@pytest.mark.parametrize(
    "claim,quotes",
    [
        ("Pine 9 kWh.", ["Maple 9 kWh."]),
        ("In 2026 Cedar made €10.", ["In 2025 Cedar made €10.", "In 2026 Cedar made €12."]),
        ("The rate was .5%.", ["The rate was 5%."]),
        ("Number 1234567890123456789012345678901.", ["Number 1234567890123456789012345678902."]),
        ("Version 3.11.4.", ["Version 3.11.5."]),
        ("The value is 2026.", ['{"cells":["Cedar","8"],"first_row":["Name","2026"]}']),
    ],
)
def test_reject_numbers_without_exact_support(claim, quotes):
    assert not numerical_support(claim, quotes)


def test_long_literal_is_still_checked():
    phrase = "unsupported claim " * 16
    assert not quoted_support(f'The report said "{phrase}".', ["Something else."])


def test_context_only_citation_is_pruned_without_losing_supported_fact():
    engine = research(CAPACITY, "Cedar will launch a new battery next month.")
    engine.claims = [{"text": CAPACITY, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.claims[0]["evidence"] == ["0"]
    assert engine.claims[0]["independent_sources"] == 1
    assert engine.metrics["context_only_citations"] == 1
    assert engine.evidence_graph["observations"] == {"0": "0"}


def test_shared_publisher_merges_independent_domains_but_not_generic_byline():
    index = Independence()
    engine = research(CAPACITY, LAB, DISAGREEMENT)
    for source, publisher in zip(engine.sources.values(), ["Metro Data", "METRO  DATA", "Ocean News"]):
        source["metadata"] = {"og:site_name": publisher, "author": "Staff Writer"}
        index.add(source, [])
    index.apply(engine.sources)
    group, duplicate, distinct = [s["independence_group"] for s in engine.sources.values()]
    assert group == duplicate != distinct


def test_scoped_website_conflicts_do_not_mix_dates_or_subjects():
    from app.research.graph import Observations

    engine = research(
        CAPACITY,
        "Cedar battery capacity was 19 kWh in 2020.",
        "Maple battery capacity is 19 kWh.",
        DISAGREEMENT,
        "The battery is not available.",
    )
    index = Observations(engine.evidence)
    assert index.contrary(CAPACITY) == {"3": "different_value"}
    assert index.contrary("The battery is available.") == {"4": "opposite_polarity"}
    assert not index.contrary("The battery is available in Lagos.")


async def test_recovery_keeps_dispute_and_does_not_repeat_model_calls():
    checkpoints = []

    async def checkpoint(state):
        checkpoints.append(state)

    engine = research(CAPACITY, LAB, DISAGREEMENT, checkpoint=checkpoint)
    engine.search_done = True
    engine.claims = [{"text": CAPACITY, "kind": "fact", "evidence": ["0", "1"]}]
    await engine.complete_synthesis()
    assert engine.result_quality == "partial"
    recovered = research(saved=checkpoints[-1], usage={"model_calls": 3})
    assert recovered.resumed
    result = await recovered.run()
    assert result["quality"] == "partial"
    assert result["metrics"]["model_calls"] == 3
    assert result["metrics"]["claims_verified"] == 0
    assert result["metrics"]["disputed_claims"] == 1
    assert all(claim["kind"] == "excerpt" for claim in result["claims"])
    graph = result["evidence_graph"]
    assert graph == engine.evidence_graph
    assert graph["conflicts"] == [{"evidence": ["0", "1", "2"], "reason": "different_value"}]
    assert set(graph["observations"].values()) == {"0", "1", "2"}
    assert "19 kWh" in result["answer"] and "12 kWh" in result["answer"]


@pytest.mark.parametrize("change", ["scope", "offered", "parents"])
def test_restoration_cannot_rebind_a_quote_or_scope(change):
    engine = research(CAPACITY)
    state = freeze(engine)
    if change == "scope":
        state["scope"] = "changed"
    if change == "offered":
        state["synthesis_state"] = {"presented": [{"id": "0", "quote": DISAGREEMENT, "kind": "quote"}]}
    if change == "parents":
        state["independence"]["parents"] = {"x": "y", "y": "x"}
    after = research(saved=state, usage={"model_calls": 4})
    assert not after.resumed and not after.evidence and after.result_quality == "partial"
    assert after.metrics["model_calls"] == 4


def test_legacy_recovery_validates_content_addressed_observations():
    engine = research(CAPACITY)
    source = engine.sources["0"]
    source.update(
        title="Article", retrieved_at=1000, published_at=None, content_hash="digest", query="battery", metadata={}
    )
    row = quote_record(source, CAPACITY, "block:1")
    engine.evidence = {row["id"]: row}
    state = freeze(engine)
    state.update(version=2, policy=policy_stamp(2))
    state.pop("scope")
    assert research(saved=state).resumed
    state["evidence"][row["id"]]["quote"] = DISAGREEMENT
    assert not valid_reference(row["id"], state["evidence"], state["sources"])
    assert not research(saved=state).resumed


async def test_independent_evidence_fits_one_fact_check_pair(monkeypatch):
    engine = research(CAPACITY, LAB)
    calls = []

    async def ask(kind, prompt, schema, data, **kwargs):
        calls.append(kind)
        ids = [item["id"] for item in data["evidence"]]
        assert set(ids) == {"0", "1"}
        if kind == "research_synthesis":
            return Summary(claims=[{"text": CAPACITY, "kind": "fact", "evidence": ids}])
        assert "country" in data and "long_term_hints_untrusted" not in data
        return Verification(checks=[{"claim": 0, "status": "supported", "evidence": ids}])

    monkeypatch.setattr(engine, "ask", ask)
    await engine.synthesize()
    assert calls == ["research_synthesis", "research_verify"]
    assert engine.result_quality == "complete"
    assert engine.claims[0]["independent_sources"] == 2
    assert set(engine.evidence_graph["claims"][0]["anchors"]) == {"cedar", "battery", "capacity"}


def test_coverage_reopens_on_contradiction_and_stale_publication():
    engine = research(CAPACITY, DISAGREEMENT)
    plan = GapPlan("Cedar capacity")
    assessment = Coverage(checks=[{"question_id": "q1", "status": "covered", "evidence": ["0"]}])
    plan.apply(assessment, {"0"}, engine.sources, engine.evidence)
    assert not plan.complete()
    assert plan.pending()[0].status == "conflicting" and "1" in plan.pending()[0].evidence
    engine.sources["0"]["published_at"] = "2000-01-01"
    plan.apply(assessment, {"0"}, engine.sources, {"0": engine.evidence["0"]}, freshness="week")
    assert plan.pending()[0].status == "partial"


async def test_planning_deduplicates_and_drops_model_url_parameters(monkeypatch):
    engine = research()

    async def ask(*args, **kwargs):
        return Plan(queries=["VERIFY MEASURED battery capacity", "https://example.org/data?tracking=sample"])

    monkeypatch.setattr(engine, "ask", ask)
    result = await engine.plan(0)
    assert result.count("Verify measured battery capacity") == 1
    assert "site:example.org" in result
    assert all("tracking" not in query and "VERIFY MEASURED" not in query for query in result)


def test_country_and_publication_hints_break_relevant_ties_only():
    def hit(domain, title):
        url = f"https://{domain}/"
        return Hit(title, url, url, "", "fixture", domain, None, time.time(), 1, "web", {}, "battery")

    first = hit("alpha.org", "Battery measurements")
    local = hit("zulu.ng", "Battery measurements")
    unrelated = hit("omega.ng", "Unrelated publication")
    assert rank_hits([[first, local, unrelated]], "Battery measurements", country="NG")[0] == local
    fresh = replace(local, published=datetime.now(timezone.utc).isoformat())
    old = replace(first, published="2000-01-01")
    assert rank_hits([[old, fresh, unrelated]], "Battery measurements", freshness="month")[0] == fresh


@pytest.mark.parametrize("observation", ["Maple costs €15.", "Cedar costs €10, maple costs €15."])
def test_single_citation_cannot_swap_a_named_quantity_in_quick_mode(observation):
    claim = "Cedar costs €15."
    assert not numerical_support(claim, [observation])
    engine = research(observation, mode=Mode.QUICK)
    engine.claims = [{"text": claim, "kind": "fact", "evidence": ["0"]}]
    engine.audit_final_claims()
    assert not engine.claims and engine.result_quality == "partial"


@pytest.mark.parametrize(
    "phrase,observation,supported",
    [
        ('The label is "approved".', "The package is unapproved.", False),
        ("The label is “active”.", "Only inactive users.", False),
        ('Status "OK".', "The token did not match.", False),
        ('Report says "fast response".', "The report promises a fast response time.", True),
        ('Report says "fast response".', "An ultrafast response time.", False),
        ('The label is "approved".', "Status: Approved!", True),
    ],
)
def test_quoted_literal_boundaries(phrase, observation, supported):
    assert quoted_support(phrase, [observation]) is supported


def test_directional_comparison_does_not_round_large_operands():
    from app.agent.research import comparison_number_supported

    assert not comparison_number_supported(
        "Cedar costs €1000000000000000000000000000000 more than Maple.",
        ["Cedar costs €1000000000000000000000000000002.", "Maple costs €1."],
    )


def test_same_predicate_is_not_corroboration_for_a_different_subject():
    text = "Cedar is a licensed laboratory."
    engine = research(text, "Maple is a licensed laboratory.")
    engine.claims = [{"text": text, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert engine.claims[0]["evidence"] == ["0"]
    engine.claims = [{"text": text, "kind": "fact", "evidence": ["1"]}]
    engine.audit_final_claims()
    assert not engine.claims


def test_exact_witness_does_not_credit_an_unrelated_same_source_passage():
    engine = research(CAPACITY, LAB, "The office is closed until Tuesday.")
    engine.evidence["2"]["source_id"] = "0"
    engine.claims = [{"text": CAPACITY, "kind": "fact", "evidence": ["0", "1", "2"]}]
    engine.audit_final_claims()
    assert engine.claims[0]["evidence"] == ["0", "1"]
    assert engine.result_quality == "complete"
    assert engine.metrics["context_only_citations"] == 1


def test_paraphrase_cannot_hide_a_disputed_measurement():
    engine = research(CAPACITY, LAB, DISAGREEMENT)
    engine.claims = [{"text": "Cedar stores 12 kWh.", "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert engine.metrics["disputed_claims"] == 1
    assert all(c["kind"] == "excerpt" for c in engine.claims)


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("mode", [Mode.FACT_CHECK, Mode.QUICK])
async def test_recovery_recomputes_potential_origins_for_finished_synthesis(legacy, mode):
    engine = research(CAPACITY, LAB, mode=mode)
    engine.search_done = engine.synthesis_done = True
    for source in engine.sources.values():
        source["metadata"] = {"og:site_name": "Same News Service"}
    engine.claims = [{"kind": "fact", "text": CAPACITY, "evidence": ["0", "1"], "independent_sources": 2}]
    state = freeze(engine)
    if legacy:
        state.update(version=2, policy=policy_stamp(2))
        state.pop("scope")
    resumed = research(saved=state, mode=mode)
    assert resumed.resumed
    result = await resumed.run()
    assert result["quality"] == "partial"
    assert result["claims"][0]["independent_sources"] == 1
    assert result["metrics"]["shared_origin_sources"] == 2


@pytest.mark.parametrize(
    "claim,observations",
    [
        ("Alpha grew 1,23%.", ["Alpha grew 5%.", "Yesterday Alpha grew 5%."]),
        (
            "Alpha costs $100 and Beta costs $50.",
            ["Alpha costs $50 Beta costs $100.", "Beta costs $100 Alpha costs $50."],
        ),
        ("The Alpha test failed.", ["The Alpha test passed.", "An independent review found the Alpha test passed."]),
        ("The Alpha test passed.", ["Our Alpha test failed.", "The Alpha test failed."]),
        ("The Alpha test failed.", ["Yesterday the Alpha test passed.", "We report that Alpha passed."]),
    ],
)
def test_wrong_outcome_or_misbound_measurement_is_not_publishable(claim, observations):
    engine = research(*observations)
    engine.claims = [{"text": claim, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert all(row["kind"] != "fact" for row in engine.claims)


@pytest.mark.parametrize(
    "claim,observations",
    [
        ("Alpha grew 1,23%.", ["Alpha grew 1,23%.", "Yesterday Alpha grew 1.23%."]),
        (
            "Alpha costs $100 and Beta costs $50.",
            ["Alpha costs $100 Beta costs $50.", "Beta costs $50 Alpha costs $100."],
        ),
        ("The Alpha test failed.", ["The Alpha test failed.", "Our Alpha test failed."]),
    ],
)
def test_attributed_literal_controls_remain_eligible(claim, observations):
    engine = research(*observations)
    engine.claims = [{"text": claim, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "complete"
    assert engine.claims[0]["text"] == claim


@pytest.mark.parametrize(
    "claim,obs",
    [
        ("In 2020 Alpha sold 10.", "In 2020 Alpha sold 20. In 2021 Alpha sold 10."),
        ("In 2020, Alpha sold 10.", "In 2020, Alpha sold 20. In 2021, Alpha sold 10."),
        ("On 2020-01-01 Alpha sold 10.", "On 2020-01-01 Alpha sold 20. On 2020-05-25 Alpha sold 10."),
        ("Alpha costs €1234,567.", "Alpha costs €1234567."),
        ("Alpha costs €1.234,56.", "Alpha costs €1.23."),
        ("Alpha grew 12,3456%.", "Alpha grew 12345."),
        ("Alpha grew 1,23,456%.", "Alpha grew 5%."),
    ],
)
def test_period_and_separator_publication_rejections(claim, obs):
    quotes = [obs, "Our review: " + obs]
    assert not numerical_support(claim, quotes)
    engine = research(*quotes)
    engine.claims = [{"text": claim, "kind": "fact", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial" and not engine.claims


@pytest.mark.parametrize(
    "claim,obs",
    [
        ("In 2020 Alpha sold 10.", "In 2020 Alpha sold 10. In 2021 Alpha sold 20."),
        ("On 2020-01-01 Alpha sold 10.", "On 2020-01-01 Alpha sold 10."),
        ("Alpha costs €1234,567.", "Alpha costs €1234.567."),
        ("Alpha costs €1.234,56.", "Alpha costs €1,234.56."),
        ("Alpha costs €1.234.567,89.", "Alpha costs €1,234,567.89."),
        ("Alpha grew 12,3456%.", "Alpha grew 12.3456 percent."),
        ("Alpha costs €123,456.", "Alpha costs €123456."),
    ],
)
def test_period_and_separator_controls(claim, obs):
    assert numerical_support(claim, [obs])


@pytest.mark.parametrize(
    "observations",
    [
        "Alpha sold 20 in 2020 Alpha sold 10 in 2021.",
        "In 2020 Alpha sold 20 In 2021 Alpha sold 10.",
    ],
)
def test_compact_temporal_rows_preserve_prefix_and_suffix_dates(observations):
    assert numerical_support("In 2020 Alpha sold 20.", [observations])
    assert numerical_support("In 2021 Alpha sold 10.", [observations])
    assert not numerical_support("In 2020 Alpha sold 10.", [observations])
    assert not numerical_support("In 2021 Alpha sold 20.", [observations])
