"""Support a card description without transferring a predicate between records."""
import pytest

from app.agent.answer_scope import research_gaps
from app.agent.claim_review import Assertion, analyze
from app.agent.research import comparison_dimensions, comparison_entities, ranking_gap
from app.research.statements import record_supported


@pytest.mark.parametrize(("quote", "valid"), [
    ("Inspects heating systems in commercial buildings.", True),
    ("It inspects heating systems in commercial buildings.", True),
    ("It does not inspect heating systems in commercial buildings.", False),
    ("Atlas inspects heating systems in commercial buildings.", False),
    ("John inspects heating systems in commercial buildings.", False),
    ("Atlas can inspect heating systems in commercial buildings.", False),
    ("Inspects heating systems in commercial buildings?", False),
    ("Provides privacy training for receptionists.", False),
    ("Plans to inspect heating systems in commercial buildings.", False),
])
def test_description_requires_predicate_under_the_same_subject(quote, valid):
    claim = "Delta inspects heating systems in commercial buildings."
    item = Assertion(1, claim, ("a",), ("Delta",))
    assert (not analyze([item], {"a": quote}, ())) == valid
    assert not record_supported(claim, [quote], ("Amber",))


def test_no_recombination_or_unverified_numeric_or_secondary_statement():
    quotes = ["Inspects commercial buildings in the city.", "Repairs solar heating systems."]
    for claim in ["Delta repairs solar heating systems.", "Delta inspects 30 commercial buildings.",
                  "Delta inspects commercial buildings. Delta repairs solar heating systems."]:
        assert not record_supported(claim, quotes, ("Delta", "Lake"))
    assert not record_supported("Lake repairs solar heating systems.", quotes, ())


def test_relative_fit_rechecks_all_named_options_and_the_requested_topic():
    objective = "Rank North and South by suitability for freight routing"
    assert comparison_entities(objective) == ["North", "South"]
    assert comparison_dimensions(objective) == []
    assert comparison_dimensions("Rank North and South by price and availability") == ["price", "availability"]
    north = {"id": "1", "quote": "Provides freight routing for commercial drivers.", "record_subject": "North"}
    south = {"id": "2", "quote": "Operates local warehouses for grocery chains.", "record_subject": "South"}
    assert not ranking_gap(objective, [north, south])
    assert ranking_gap(objective, [north, north])
    assert ranking_gap(objective, [south, {**north, "record_subject": "South"}])
    assert ranking_gap(objective, [south, {**south, "record_subject": "North"}])
    claims = [{"text": "North ranks first for freight routing.", "evidence_ids": ["1"]}]
    assert research_gaps({"objective": objective}, [], [north, south], claims)
