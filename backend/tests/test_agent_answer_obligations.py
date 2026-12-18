"""Recheck answer evidence across collection, verification and durable publication."""
from copy import deepcopy

import pytest

from app.agent.answer_scope import approved_claims, observed_coverage, research_gaps
from app.agent.claim_review import publishable
from app.agent.contracts import Claim, Verification
from app.agent.planning import evaluate, initial_plan, reconcile_observations, specification
from app.agent.review_protocol import FIELD_CONTEXT, publication


def plan(question, *criteria):
    rules = list(criteria or [question])
    state = initial_plan(specification(question, rules, {}, ["example.org"]), 10)
    state["research_requirements"] = {"entities": [], "criteria": rules}
    return state


def observed(text, number=1, **extra):
    return dict(id=str(number), step_id=number, quote=text, url=f"https://example.org/{number}",
                extraction_method="rendered_dom", verification_status="verified", **extra)


def test_temporal_qualifier_and_entity_survive_criteria_split_and_resume():
    rules = ["Who commissioned the Valley mural?", "When was it restored?"]
    state = plan("Who commissioned the Valley mural and when was it restored?", *rules)
    first = observed("R. Patel commissioned the Valley mural.", criteria_hints=rules)
    second = observed("Valley mural restoration program announced in 2010.", 2, criteria_hints=rules)
    correct = observed("The Valley mural was restored in 2014.", 3)
    for candidate, expected in [(second, []), (correct, ["3"])]:
        coverage = observed_coverage(state["specification"], [first, candidate], **state["research_requirements"])
        assert coverage["criteria"][rules[1]] == expected
    evaluate(state, {"url": first["url"]}, [first, correct])
    assert state["active_subtask"] == "verify"
    assert "collect" in reconcile_observations(state, [first, second])


@pytest.mark.parametrize("attribute", FIELD_CONTEXT)
def test_field_context_is_bound_in_plan_verifier_receipt_and_publication(attribute):
    question = "What is the code of the Fennel route?"
    state = plan(question)
    row = observed("Code: F9", heading="Fennel route", source_title="Fennel route", row=True)
    evaluate(state, {"url": row["url"]}, [row], verified=True, verified_criteria={question: ["1"]})
    claims = [{"text": row["quote"], "evidence_ids": ["1"]}]
    checks = [{"criterion": question, "met": True, "evidence_ids": ["1"]}]
    result = {"evidence": [row], "claims": claims, "verification": {"complete": True, "checks": checks}}
    memory = {"planning": state, "evidence": [deepcopy(row)]}
    assert publishable(result, memory)
    original = publication([(row["quote"], ["1"])], {"1": row})
    row[attribute] = False if attribute == "row" else "Other"
    assert not publishable(result, memory)
    assert original != publication([(row["quote"], ["1"])], {"1": row})
    with pytest.raises(ValueError, match="substituted"):
        reconcile_observations(state, [row])


def test_unapproved_proposal_ids_cannot_supply_missing_corroboration():
    question = "What is the mass of the Granite module? Cite two independent sources."
    rows = [observed("The Granite module has a mass of 12 kg."),
            {**observed("A Granite module mass of 12 kg was documented.", 2), "url": "https://example.net/"}]
    claim = Claim(text=rows[0]["quote"], evidence_ids=["1", "2"])
    label = "Claim 1: " + claim.text
    verify = Verification(complete=True, explanation="Synthetic positive", checks=[
        dict(criterion=question, met=True, evidence_ids=["1", "2"]),
        dict(criterion=label, met=True, evidence_ids=["1"]),
    ])
    approved = approved_claims([claim], verify.checks, {label})
    assert approved[0]["evidence_ids"] == ["1"]
    assert "source_count" in research_gaps(plan(question)["specification"], verify.model_dump()["checks"], rows, approved)


@pytest.mark.parametrize("correct", [True, False])
def test_joint_counts_must_pass_per_subject_at_worker_publication(correct):
    from types import SimpleNamespace

    from app.agent.outcomes import quantity_request, receipt_for
    from app.agent.routing import select_route

    question = "List exactly two facts about Hudson Harbor and one fact about Byers Port."
    assert select_route(question, {}).name == "research"
    assert quantity_request(question) == {"unit": "claims", "minimum": 3, "maximum": None}
    last = "Byers Port offers maintenance." if correct else "Hudson Harbor offers maintenance."
    rows = [observed(quote, n) for n, quote in enumerate((
        "Hudson Harbor operates daily.", "Hudson Harbor has 36 moorings.", last
    ), 1)]
    claims = [dict(text=row["quote"], evidence_ids=[row["id"]]) for row in rows]
    checks = [{"criterion": question, "met": True, "evidence_ids": ["1", "2", "3"]}]
    result = {"claims": claims, "evidence": rows, "verification": {"complete": True, "checks": checks}}
    task = SimpleNamespace(memory={"planning": plan(question)}, objective=question, options={})
    job = SimpleNamespace(execution_state={}, snapshot={})
    receipt = receipt_for(task, job, result, publishable=True)
    assert receipt["required_count"] == 3
    assert (receipt["outcome"] == "verified_complete") is correct
    assert ("fact_count" in receipt["missing"]) is not correct


def test_citation_instructions_and_inventory_counts_remain_separate():
    from app.agent.outcomes import quantity_request
    from app.agent.routing import select_route

    question = "What is the inscription of the Alpha plaque?"
    for directive in ["Include two references.", "Provide two independent sources."]:
        assert quantity_request(question + " " + directive) is None
        assert quantity_request(question, [directive]) is None
    assert quantity_request("List two facts about the Alpha plaque from two independent sources.") == {
        "minimum": 2, "maximum": None, "unit": "claims",
    }
    for request in ["List two independent sources.", "Find two verified sources.",
                    "List two sources for the museum. What is their title?"]:
        assert quantity_request(request) == {"minimum": 2, "maximum": None}
        assert select_route(request, {}).name == "enumeration"
    assert select_route("List two facts about heritage buildings then submit a form.", {}).name == "workflow"


def test_sources_are_checked_on_assigned_citations_in_collection_restore_and_review():
    question = "What is the mass of the Granite module?"
    rule = "Provide two independent sources."
    state = plan(f"{question} {rule}", question, rule)
    records = [observed("Granite module mass is 11 kg."),
               {**observed("The measured mass of the Granite module is 11 kg.", 2), "url": "https://example.net/"}]
    options = state["research_requirements"]
    assert not observed_coverage(state["specification"], records[:1], **options)["criteria"][rule]
    assert observed_coverage(state["specification"], records, **options)["criteria"][rule] == ["1", "2"]
    evaluate(state, {"url": records[0]["url"]}, records)
    assert state["active_subtask"] == "verify"
    assert "collect" in reconcile_observations(state, records[:1])
    claims = [dict(text=row["quote"], evidence_ids=[row["id"]]) for row in records]
    checks = [dict(criterion=c, met=True, evidence_ids=["1", "2"]) for c in (question, rule)]
    assert not research_gaps(state["specification"], checks, records, claims)
    checks[1]["evidence_ids"] = ["1"]
    assert rule in research_gaps(state["specification"], checks, records, claims)


def test_joint_criterion_cannot_advance_on_only_one_of_its_two_sources():
    question = "What is the mass of the Granite module? Provide two independent sources."
    state = plan(question)
    row = observed("A Granite module has a mass of 11 kg.", criteria_hints=[question])
    evaluate(state, {"url": row["url"]}, [row])
    assert state["plan"]["subtasks"][1]["status"] != "completed"
