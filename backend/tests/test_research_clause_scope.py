"""Bind follow-up attributes, evidence and counterevidence on both research routes."""

import pytest

from app.agent.answer_scope import research_gaps
from app.agent.routing import factual_question, select_route
from app.research.coverage import coverage_gaps
from app.research.graph import Observations
from app.research.requirements import facets
from test_factual_obligations import fixture
from test_research_objective import answer, engine


QUESTION = "What is the price of the Acorn permit?"
PRICE = "The price of the Acorn permit is £13."
TRANSFER = "The Acorn permit is transferable until the first inspection."
OTHER = "The Acorn permit covers a single household."


def both_routes(question, passages, selected, *, complete):
    claims, rows = fixture(*passages)
    proposed = [claims[i] for i in selected]
    spec = {"objective": question, "success_criteria": [question]}
    checks = [{"criterion": question, "met": True, "evidence_ids": list(rows)}]
    gaps = coverage_gaps(question, [], proposed, rows)
    assert research_gaps(spec, checks, rows.values(), proposed) == gaps
    assert (not gaps) is complete


@pytest.mark.parametrize("directive", [
    "? Include the transfer policy.", "? Please specify its transfer rules.",
    " and state the transfer policy.", ", and also report the transfer conditions.",
    "? Mention the transfer policy of the Acorn permit.",
])
def test_explicit_second_field_is_required_in_the_answer_and_its_own_source(directive):
    question = QUESTION[:-1] + directive + " Cite your source."
    both_routes(question, [PRICE, OTHER], [0, 1], complete=False)
    both_routes(question, [PRICE, TRANSFER], [0], complete=False)
    both_routes(question, [PRICE, TRANSFER], [0, 1], complete=True)
    both_routes(question, [PRICE, TRANSFER.replace("Acorn", "Clover")], [0, 1], complete=False)
    both_routes(question, [PRICE, "The Acorn permit leaflet mentions the transfer policy."],
                [0, 1], complete=False)


def test_follow_up_attributes_are_separate_even_when_in_one_clause():
    question = QUESTION + " Also include the color and weight. Please cite the source."
    passages = [PRICE, "The Acorn permit color is lilac.", "The Acorn permit weight is 30 g."]
    both_routes(question, passages, [0, 1], complete=False)
    both_routes(question, passages, [0, 2], complete=False)
    both_routes(question, passages, [0, 1, 2], complete=True)
    both_routes(question, [PRICE, passages[1], "The Clover permit weight is 30 g."], [0, 1, 2], complete=False)


@pytest.mark.parametrize("addition", [
    "Include whether the Acorn permit is renewable.", "Please state whether it is renewable.",
    "Provide whether it is renewable.", "Mention if the Acorn permit is renewable.",
])
def test_embedded_question_has_its_own_positive_or_negative_answer(addition):
    question = QUESTION + " " + addition + " Cite your source."
    both_routes(question, [PRICE, OTHER], [0, 1], complete=False)
    both_routes(question, [PRICE, "The Clover permit is renewable."], [0, 1], complete=False)
    both_routes(question, [PRICE, "The Acorn permit was renewable."], [0, 1], complete=False)
    for statement in ["The Acorn permit is renewable.", "The Acorn permit is not renewable."]:
        both_routes(question, [PRICE, statement], [0, 1], complete=True)


@pytest.mark.parametrize("question", [
    "Why did Grand Park close?", "Where was Grand Park built?",
    "When did Grand Park open?", "Does South Ward own Grand Park?",
])
def test_follow_up_routes_to_research_without_enabling_single_field_lookup(question):
    request = question + " Include the construction date. Cite your source."
    assert select_route(request, {}).name == "informational"
    assert not factual_question(request)
    assert select_route(request, {"output_format": "json"}).name == "configured_extraction"
    assert select_route(request, {"allow_form_input": True}).name != "informational"
    for extra in ("Include the price and pay it.", "Include the amount. Email it.", "Include a citation and upload it."):
        assert select_route(question + " " + extra, {}).name != "informational"


def test_cause_in_a_followup_cannot_be_supplied_by_an_observed_event():
    question = QUESTION + " Include why it expired."
    both_routes(question, [PRICE, "The Acorn permit expired on Friday."], [0, 1], complete=False)
    both_routes(question, [PRICE, "The Acorn permit expired because its term ended."], [0, 1], complete=True)


def test_repeated_citation_instructions_do_not_add_an_answer_field():
    question = QUESTION + " Please include a citation. Cite your source."
    both_routes(question, [PRICE], [0], complete=True)


@pytest.mark.parametrize(("field", "predicate", "supplier"), [
    ("funding source", "funded", "a municipal grant"),
    ("heating supply", "heated", "a geothermal system"),
    ("cooling source", "cooled", "a heat pump"),
])
def test_follow_up_after_a_fact_count_binds_the_supplied_resource(field, predicate, supplier):
    question = f"Give two facts about Finch Hall. Include a description of its {field}."
    fact = "Finch Hall has a mural on the north facade."
    answer = f"Finch Hall is {predicate} by {supplier}."
    both_routes(question, [fact, answer], [0, 1], complete=True)
    for irrelevant in [
        "Finch Hall is open to visitors in July.",
        f"{supplier.capitalize()} is {predicate} by Finch Hall.",
        f"Finch Hall might be {predicate} by {supplier}.",
        f"The annex of Finch Hall is {predicate} by {supplier}.",
        f"Finch Hall is {predicate}."
    ]:
        both_routes(question, [fact, answer, irrelevant], [0, 2], complete=False)


def test_quantity_identifies_the_subject_of_an_independent_follow_up_field():
    question = "Give two details about Finch Hall and include its roof color."
    records = ["Finch Hall has a purple roof color.", "Finch Hall rents out a studio.",
               "Finch Hall has a bell tower.", "Gold Hall has a green roof color."]
    both_routes(question, records, [0, 1], complete=True)
    both_routes(question, records, [1, 2, 3], complete=False)


@pytest.mark.parametrize(("statement", "complete"), [
    ("The Acorn permit is renewable each spring.", True),
    ("The Acorn permit is not renewable.", True),
    ("The Acorn permit renewal policy allows one renewal.", True),
    ("Renewals are allowed for the Acorn permit.", True),
    ("The Acorn permit renewal policy is unknown.", False),
    ("The Acorn permit renewal policy is on another page.", False),
    ("The Acorn permit renewal policy.", False),
    ("The Acorn permit renewal policy was last updated in May.", False),
    ("Visitors may read the Acorn permit renewal policy.", False),
    ("Visitors must review the Acorn permit renewal policy.", False),
    ("The Acorn permit renewal policy is discussed in the permits office.", False),
])
def test_policy_coverage_needs_an_actual_rule(statement, complete):
    question = QUESTION + " Provide the renewal policy."
    both_routes(question, [PRICE, statement], [0, 1], complete=complete)


@pytest.mark.parametrize("ending", [
    " Please include a citation.", " Cite the source.", " Cite your sources.", " Provide a reference.",
])
def test_citation_only_instruction_does_not_change_question_or_ranking(ending):
    assert factual_question("Why was Acorn withdrawn?" + ending)
    assert facets(QUESTION + ending) == facets(QUESTION)
    assert not facets(ending, context=facets(QUESTION))
    objective = "Rank Mist and Cloud by suitability for measuring rainfall." + ending
    passages = ["Mist ranks first for measuring rainfall because it is precise.",
                "Cloud ranks second for measuring rainfall because it is noisy."]
    both_routes(objective, passages, [0, 1], complete=True)
    both_routes(objective, passages, [0], complete=False)


def test_a_number_of_citations_remains_a_substantive_requirement():
    question = QUESTION + " Provide two independent citations."
    assert "source_count" in coverage_gaps(question, [], *fixture(PRICE))
    assert not factual_question("Why was Acorn withdrawn? Please include a citation and email the report.")


@pytest.mark.parametrize(("other", "conflicting"), [
    ("Quartz license remains invalid for employees in 2025.", True),
    ("Quartz license is still invalid for employees in 2025.", True),
    ("Quartz license stays invalid for employees in 2025.", True),
    ("Quartz license is no longer valid for employees in 2025.", True),
    ("Quartz license remains valid for employees in 2025.", False),
    ("Quartz license is not invalid for employees in 2025.", False),
    ("Quartz license was invalid for employees in 2025.", False),
    ("Quartz license remains invalid for employees in 2026.", False),
    ("Quartz license remains invalid for contractors in 2025.", False),
    ("Topaz license remains invalid for employees in 2025.", False),
])
def test_predicate_scope_retains_time_audience_subject_and_polarity(other, conflicting):
    baseline = "Quartz license is valid for employees in 2025."
    for first, second in [(baseline, other), (other, baseline)]:
        graph = Observations({"ref": {"quote": first}})
        assert bool(graph.contrary(second)) is conflicting


@pytest.mark.parametrize("selected", [[0, 1], [0, 2]])
async def test_follow_up_requirement_survives_final_synthesis_checkpoint(selected):
    question = QUESTION + " Include its transfer policy. Please include a citation."
    output, snapshot = await answer(question, selected, passages=[PRICE, TRANSFER, OTHER])
    restored = await engine(question, saved=snapshot).run()
    assert output["verification"] == restored["verification"]
    assert output["verification"]["complete"] is (1 in selected)


async def test_uncited_counterevidence_survives_checkpoint_and_withholds_factual_status():
    question = "Is the Slate plan available to educators? Cite the source."
    facts = ["The Slate plan is available to educators every year.",
             "The Slate plan remains unavailable to educators every year.",
             "The Slate plan offers additional storage."]
    output, snapshot = await answer(question, [0, 2], passages=facts)
    restored = await engine(question, saved=snapshot).run()
    for result in (output, restored):
        assert result["verification"]["outcome"] == "unresolved"
        assert result["metrics"]["evidence_conflicts"] > 0
        assert all(c["kind"] != "fact" or c["text"] != facts[0] for c in result["claims"])
