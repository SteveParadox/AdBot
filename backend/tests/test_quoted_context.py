"""Manual quote selection must not remove the meaning of a statement."""
import pytest

from app.agent.contracts import Decision
from app.agent.runner import AgentRunner
from app.research.statements import subject_supported


def action(text):
    return Decision(decision="EXTRACT", observation="Registration", reason="Quote the source", confidence=1,
                    expected_result="Cited registration", text=text, source_quote=text)


@pytest.mark.parametrize("original,fragment", [
    ("It is untrue that Cedar owns Meridian.", "Cedar owns Meridian"),
    ("Cedar owns Meridian only in a hypothetical merger.", "Cedar owns Meridian"),
    ("The regulator denied that Cedar owns Meridian.", "Cedar owns Meridian"),
    ("The claim that Cedar owns Meridian is false.", "Cedar owns Meridian"),
    ("Cedar rejected reports that Meridian operates the port.", "Meridian operates the port"),
    ("If Cedar owns Meridian, the filing would be necessary.", "Cedar owns Meridian"),
    ("It is not true that\nCedar owns Meridian.", "Cedar owns Meridian"),
    ("Cedar will buy Meridian if approval is received.", "Cedar will buy Meridian"),
    ("Cedar owns Meridian?", "Cedar owns Meridian"),
    ("Cedar owns Meridian only in a proposed restructuring.", "Cedar owns Meridian"),
    ("The estimated $300 price reflects shelf life.", "$300 price reflects shelf life"),
])
async def test_statement_qualifiers_survive_excerpt_selection(original, fragment):
    runner = object.__new__(AgentRunner)
    runner.memory = {"evidence": []}
    page = {"url": "https://example.test/register", "text": f"Public filings\n{original} Contact the registrar."}
    item = await runner.extract(action(fragment), page, 1)
    assert item["quote"] == original
    assert not subject_supported(fragment + ".", [item["quote"]])
    assert not subject_supported(fragment + ".", [item["quote"]], factual=False)


async def test_a_short_correct_selection_keeps_the_statement_and_reuses_its_citation():
    runner = object.__new__(AgentRunner)
    runner.memory = {"evidence": []}
    statement = "Cedar owns Meridian and operates the harbor."
    page = {"url": "https://example.test/ferry", "text": "Harbor. " + statement + " Schedule follows."}
    match = await runner.extract(action("Cedar owns Meridian"), page, 1)
    assert match["quote"] == statement
    assert subject_supported("Cedar owns Meridian.", [match["quote"]])
    assert (await runner.extract(action("operates the harbor"), page, 2))["id"] == match["id"]
    assert len(runner.memory["evidence"]) == 1
