"""No model may confer rank, coverage or distinctness by a positive vote alone."""

import pytest

from app.agent.answer_scope import research_gaps
from app.research.coverage import coverage_gaps, fact_audit
from test_factual_obligations import fixture
from test_research_objective import answer, engine


ASK = "Rank Nimbus and Flare by suitability for testing batteries."
FIRST = "Nimbus ranks first for testing batteries because it records voltage."
SECOND = "Flare ranks second for testing batteries because it only records current."


@pytest.mark.parametrize("statements,selected,ordered", [
    ((FIRST, SECOND), [0, 1], True),
    ((FIRST, SECOND), [0], False),
    ((FIRST, FIRST), [0, 1], False),
    ((FIRST, SECOND.replace("second", "first")), [0, 1], False),
    ((FIRST, SECOND.replace("second", "third")), [0, 1], False),
    ((FIRST, SECOND.replace("batteries", "wires")), [0, 1], False),
    (("Nimbus tests batteries.", "Flare tests batteries."), [0, 1], False),
])
def test_rank_needs_distinct_positions_and_relevant_evidence_for_each_option(statements, selected, ordered):
    claims, rows = fixture(*statements)
    selected = [claims[i] for i in selected]
    spec = {"objective": ASK, "success_criteria": [ASK]}
    checks = [{"criterion": ASK, "met": True, "evidence_ids": list(rows)}]
    gaps = coverage_gaps(ASK, [], selected, rows)
    assert research_gaps(spec, checks, rows.values(), selected) == gaps
    assert gaps == ([] if ordered else ["ranking_scope"])


def test_an_explicit_vote_cannot_reorder_the_observed_ranks():
    claims, rows = fixture(FIRST, SECOND)
    claims[0]["text"] = FIRST.replace("first", "second")
    claims[1]["text"] = SECOND.replace("second", "first")
    assert coverage_gaps(ASK, [], claims, rows)


def test_two_way_preference_can_reference_a_second_rendered_product_without_repeating_its_name():
    question = "Rank Onyx and Marble by fit for payroll management."
    _, rows = fixture("Handles taxes and payroll management.", "Creates catalog photographs.")
    for row, heading in zip(rows.values(), ["Onyx", "Marble"]):
        row.update(extraction_method="rendered_dom", heading=heading)
    claim = {"text": "Onyx ranks ahead for payroll management.", "evidence_ids": ["0", "1"]}
    assert not coverage_gaps(question, [], [claim], rows)
    assert coverage_gaps(question, [], [dict(claim, evidence_ids=["0"])], rows)
    assert coverage_gaps(question, [], [dict(claim, text="Marble ranks ahead for payroll management.")], rows)


@pytest.mark.parametrize("selected,valid", [([0, 1], True), ([0, 2], False)])
async def test_rank_is_recomputed_unchanged_on_recovery(selected, valid):
    statements = [FIRST, SECOND, "Nimbus has a large display."]
    result, saved = await answer(ASK, selected, passages=statements)
    restored = await engine(ASK, saved=saved).run()
    assert restored["verification"] == result["verification"]
    assert result["verification"]["complete"] is valid


@pytest.mark.parametrize("variants,distinct", [
    (("The badge price of Kestrel Hall is €4.", "Kestrel Hall charges a badge price of €4."), 1),
    (("Kestrel Hall provides free visits to students.", "Students can visit Kestrel Hall for free."), 1),
    (("Kestrel Hall provides free visits to students.", "Kestrel Hall provides free meals to students."), 2),
    (("Kestrel Hall charges €4 for admission.", "Kestrel Hall charges €4 for parking."), 2),
])
def test_rewriting_one_benefit_or_amount_is_not_a_second_fact(variants, distinct):
    claims, observed = fixture(*variants)
    item, = fact_audit("Give two distinct facts about Kestrel Hall.", [], claims, observed)
    assert item["verified"] == distinct


def test_named_answer_can_distinguish_which_item_performs_the_requested_action():
    question = "Research which device scans reports for errors"
    claims, observed = fixture("Mantis scans reports for errors.", "Copper encrypts reports for filing.")
    assert not coverage_gaps(question, [], claims[:1], observed)
    assert coverage_gaps(question, [], claims[1:], observed)
