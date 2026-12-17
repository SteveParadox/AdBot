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


@pytest.mark.parametrize("scope,observed,expected", [
    ("in France during 2024", "Pilot was outside France during 2024.", False),
    ("in France during 2024", "Pilot was in France before 2024.", False),
    ("in France during 2024", "Pilot ran in France after 2024.", False),
    ("in France during 2024", "Pilot ran in France on 2024-07-14.", True),
    ("in France and Spain in 2024", "Pilot ran in France in 2024.", False),
    ("in France and Spain in 2024", "Pilot ran in France in 2024. Pilot began in Spain in 2023.", False),
    ("in France and Spain in 2024", "Pilot ran in France and Spain in 2024.", True),
    ("in France in 2024 and 2025", "Pilot ran in France in 2024.", False),
    ("in France in 2024 and 2025", "Pilot ran in France in 2024. Pilot ran in France in 2025.", True),
    ("in France in 2024 and in Spain in 2025", "Pilot ran in France in 2025. Pilot ran in Spain in 2024.", False),
    ("in France in 2024 and in Spain in 2025", "Pilot ran in France in 2024. Pilot ran in Spain in 2025.", True),
    ("in France during 2024", "Pilot was in France in 2023, then Spain in 2024.", False),
    # A direct negative finding is relevant to a verification question.
    ("in France during 2024", "The pilot was not in France during 2024.", True),
])
def test_event_place_and_time_remain_paired_in_explicit_lists(scope, observed, expected):
    results = checks("Verify the pilot " + scope, {"a": {"quote": observed}})
    assert results and all(row["evidence"] for row in results) == expected


@pytest.mark.parametrize("scope,observed,expected", [
    ("before 2023", "on 2022-12-14", True),
    ("before 2023", "in 2023", False),
    ("after 2023", "in 2022", False),
    ("after 2023", "on 2023-02-13", False),
    ("after 2023-02-14", "on 2023-02-15", True),
    ("before 2023-02-14", "in 2023", False),
    ("on 2023-02-29", "on 2023-02-29", False),
    ("in 2023", "on 2023-02-29", False),
    ("in 2024", "on 2024-02-29", True),
])
def test_deadline_uses_event_date_with_observed_precision(scope, observed, expected):
    results = checks("Verify the pilot in France " + scope, {"x": {"quote": "Pilot ran in France " + observed}})
    assert results and all(row["evidence"] for row in results) == expected


def test_excessive_constraints_stay_explicitly_unresolved():
    years = ", ".join(map(str, range(2000, 2020)))
    result = checks("Find measurements in " + years, {"a": {"quote": "Measurements in " + years}})
    assert len(result) == 13
    assert result[-1] == {"unassessed": 8, "evidence": []}
