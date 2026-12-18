"""An observed merchant can share its legal name with an apparent pair of exclusions."""
import pytest

from app.research.shopping_request import purchase_request
from test_research_memory import context, saved, turn
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("merchant,clause,expected", [
    ("Coast and Harbor", "excluding items sold by Coast and Harbor", 1),
    ("Coast & Harbor", "excluding items sold by Coast and Harbor", 1),
    ("Coast and Harbor", "without items listed by Coast and Harbor", 1),
    ("North & South Group", "other than products supplied by North and South Group", 1),
    ("North and South Group", "other than products supplied by North & South Group", 1),
    ("N&J and South Group", "other than products supplied by N&J and South Group", 1),
    ("North and South", "excluding items sold by North & South and Ridge", 1),
    ("North", "excluding items sold by North & South", 2),
    ("Coast", "excluding items sold by Coast and Harbor", 1),
    ("Harbor", "excluding items sold by Coast and Harbor", 1),
    ("Coast and Harbor Station", "excluding items sold by Coast and Harbor", 2),
    ("Coast and Harbor", "excluding items sold by Coast and Harbor Station", 2),
    ("Coast and Harbor", "excluding items sold by Coast and excluding items sold by Harbor", 2),
    ("Coast and Harbor", "excluding items sold by Coast and items listed by Harbor", 2),
])
async def test_joined_names_preserve_both_readings_without_broadening_separate_clauses(merchant, clause, expected):
    goal = f"Find two fountains under €50 each {clause}."
    request = purchase_request(goal)
    assert not request.unresolved
    assert purchase_request(request.inventory_scope()) == request
    previous = turn("first", goal, country=None, memory=saved(context(goal, [])))
    revised = context("Raise my budget to €65.", [previous])
    assert purchase_request(revised["constraints"]) == request
    session = purchase(goal)
    add(session, 1, model="AB21", retailer=merchant)
    add(session, 2, model="XM62", retailer="Rain House")
    await assert_verdict(session, expected, expected == 2)
    first = next(p for p in session.products if p["model"] == "AB21")
    facts = [c["text"] for c in session.claims if c["kind"] == "fact"]
    assert any("AB21" in text for text in facts) == (expected == 2)
    if expected == 1 and merchant not in {"Coast", "Harbor"}:
        assert first["suitability"]["status"] == "unknown"
