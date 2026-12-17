"""The location and date of an event cannot be established by source hints."""

import pytest

from app.research.contracts import Question
from app.research.gaps import Coverage, GapPlan
from app.research.scope import checks
from test_research_graph import research


@pytest.mark.parametrize("event,country,year,expected", [
    ("Pilot", "France", 2021, True),
    ("Pilot", "France", 2022, False),
    ("Pilot", "Norway", 2021, False),
    ("Concert", "France", 2021, False),
])
def test_grade_uses_cited_location_period_and_subject(event, country, year, expected):
    question = "Verify the pilot in France during 2021"
    first = f"{event} approval in {country} during {year}."
    engine = research(first, f"In {year} there was {event.lower()} approval in {country}.")
    engine.question = Question(question=question, country="FR")
    for identifier, source in engine.sources.items():
        source["published_at"] = engine.evidence[identifier]["published_at"] = "2021-03-15"
    ids = list(engine.evidence)
    plan = GapPlan(question)
    plan.apply(Coverage(checks=[{"question_id": "q1", "status": "covered", "evidence": ids}]),
               set(ids), engine.sources, engine.evidence)
    assert plan.complete() is expected
    engine.claims = [{"kind": "fact", "text": first, "evidence": ids}]
    engine.audit_final_claims()
    assert (engine.result_quality == "complete") is expected
    assert engine.evidence_graph["objective_scope"] == [
        {"country": "FR", "period": "2021", "evidence": ids if expected else []}
    ]


def test_implicit_search_locale_does_not_introduce_a_new_requirement():
    assert not checks("Where is the conference?", {"a": {"quote": "The event is in Germany."}})
    assert not checks("How much is the camera worth?", {})


def test_one_record_cannot_mix_statements_to_earn_joint_coverage():
    question = "Verify the conference in Latvia in 2023"
    data = {"a": {"quote": "The conference was in Latvia in 2022. We returned in 2023."}}
    assert checks(question, data)[0]["evidence"] == []
    data["b"] = {"quote": "The conference opened in Latvia on 2023-07-13."}
    assert checks(question, data)[0]["evidence"] == ["b"]


def test_unrelated_coverage_verdict_reopens_gap():
    plan = GapPlan("Check permeability")
    evidence = {"x": {"source_id": "s", "quote": "The store opens at noon."}}
    sources = {"s": {"independence_group": "domain"}}
    plan.apply(Coverage(checks=[{"question_id": "q1", "status": "covered", "evidence": ["x"]}]),
               {"x"}, sources, evidence)
    assert plan.pending()[0].status == "partial"
