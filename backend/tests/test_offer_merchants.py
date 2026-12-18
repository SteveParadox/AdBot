"""Merchant ownership cannot be inferred from a product's manufacturer or page hostname."""
from copy import deepcopy
import time

import pytest

from app.research.publication import publishable
from app.research.shopping_request import purchase_request
from test_research_memory import context, saved, turn
from test_shopping_verification import add, assert_verdict, purchase, runner


@pytest.mark.parametrize("phrase", [
    "not sold by Stone Market",
    "not offered by Stone Market",
    "excluding items sold by Stone Market",
    "excluding offers listed by Stone Market",
    "excluding the seller Stone Market",
    "except from retailer Stone Market",
    "other than supplier Stone Market",
    "except for products supplied by Stone Market",
    "excluding items from the vendor Stone Market",
    "not from the merchant Stone Market",
])
async def test_negative_retailer_qualifies_the_merchant_only(phrase):
    goal = f"Find two fountains {phrase} under €60 each."
    session = purchase(goal)
    add(session, 1, model="A2", brand="Willow", retailer="STONE MARKET.")
    add(session, 2, model="B3", brand="Stone Market", retailer="Stone Marketplace")
    await assert_verdict(session, 1, False)
    selected = session.evidence_graph["objective_checks"]["shopping"]["evidence_ids"]
    assert [p["model"] for p in session.products if p["evidence_id"] in selected] == ["B3"]
    assert all("A2" not in c["text"] for c in session.claims if c["kind"] == "fact")
    request = purchase_request(goal)
    assert request.subject == ("fountain",)
    assert not request.unresolved
    assert purchase_request(request.inventory_scope()) == request
    prior = turn("first", goal, country=None, memory=saved(context(goal, [])))
    revised = context("Raise my budget to €65.", [prior])
    assert purchase_request(revised["constraints"]) == request


@pytest.mark.parametrize("clause", [
    "excluding items sold by Stone Market",
    "except from retailer Stone Market",
    "excluding the seller Stone Market",
    "not sold by Stone Market",
])
@pytest.mark.parametrize("seller,expected", [("Stone Market", 1), ("Wood Hall", 2), (None, 1)])
async def test_postposed_merchant_exclusion_requires_observed_names(clause, seller, expected):
    session = purchase(f"Find two fountains under €50 each {clause}.")
    add(session, 1, model="A10", retailer=seller)
    add(session, 2, model="B12", retailer="Willow Market")
    await assert_verdict(session, expected, expected == 2)
    if seller is None:
        fallback = next(p for p in session.products if p["model"] == "A10")
        assert fallback["suitability"]["status"] == "unknown"


async def test_seller_and_manufacturer_exclusions_remain_independent():
    session = purchase("Find two fountains excluding models made by Maple and excluding items sold by Rain Hall.")
    add(session, 1, model="A2", brand="Maple", retailer="Wind")
    add(session, 2, model="B3", brand="Lake", retailer="Rain Hall")
    add(session, 3, model="C4", brand="Rain Hall", retailer="Maple")
    await assert_verdict(session, 1, False)
    selected = session.evidence_graph["objective_checks"]["shopping"]["evidence_ids"]
    assert [p["model"] for p in session.products if p["evidence_id"] in selected] == ["C4"]


def test_contradictory_seller_restrictions_are_unresolved():
    request = purchase_request("Find two fountains sold by Willow Hall excluding the retailer Willow-Hall.")
    assert request.unresolved and request.inventory_scope() is None


async def test_source_domain_cannot_be_promoted_to_declared_seller_after_review():
    session = purchase("Find two products excluding items sold by Willow Hall under €60.")
    add(session, 1, model="A10")
    add(session, 2, model="B12", retailer="Rain Market")
    result = await session.run()
    assert result["verification"]["shopping"]["verified"] == 1
    assert all("A10" not in c["text"] for c in session.claims if c["kind"] == "fact")
    assert publishable(runner(session, result), time.time())
    changed = deepcopy(result)
    fallback = next(p for p in changed["products"] if p["model"] == "A10")
    fallback["seller_observed"] = True
    assert not publishable(runner(session, changed), time.time())
