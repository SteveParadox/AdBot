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
