"""Seller conjunctions should neither invert a restriction nor swallow another requirement."""
import pytest

from app.research.shopping_request import purchase_request
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("clause", [
    "excluding items sold by North Supply and South Station",
    "excluding items sold by North Supply and listed by South Station",
    "except those offered by North Supply and those supplied by South Station",
    "other than sellers North Supply and South Station",
    "excluding the seller North Supply and the seller South Station",
    "not through North Supply and South Station",
    "excluding items sold by North Supply and excluding items sold by South Station",
])
@pytest.mark.parametrize("second,expected", [("SOUTH STATION.", 1), ("West Outlet", 2)])
async def test_paired_seller_exclusions_bind_to_both_merchant_names(clause, second, expected):
    goal = f"Find two fountains under €55 each {clause}."
    request = purchase_request(goal)
    assert not request.unresolved and not request.criteria.seller
    assert request.criteria.excluded_sellers == ("north supply", "south station")
    assert purchase_request(request.inventory_scope()) == request
    session = purchase(goal)
    add(session, 1, model="AB11", retailer="North Supply")
    add(session, 2, model="XY12", retailer=second)
    add(session, 3, model="DE13", retailer="Rain House")
    await assert_verdict(session, expected, expected == 2)
    credit = session.evidence_graph["objective_checks"]["shopping"]["evidence_ids"]
    selected = {p["retailer"] for p in session.products if p["evidence_id"] in credit}
    assert selected == ({"Rain House", "West Outlet"} if expected == 2 else {"Rain House"})
    facts = [c["text"] for c in session.claims if c["kind"] == "fact"]
    assert all("AB11" not in c for c in facts)
    if expected == 1:
        assert all("XY12" not in c for c in facts)


@pytest.mark.parametrize("clause", [
    "excluding items sold by North Supply and with at least 5 liters of capacity",
    "excluding items sold by North Supply and in stock",
    "excluding items sold by North Supply and manufactured by Ridge",
    "excluding items sold by North Supply and from the Ridge brand",
    "excluding items sold by North Supply and under €55 each",
    "excluding items sold by North Supply and costing less than €55",
    "excluding items sold by North Supply and free shipping",
    "excluding items sold by North Supply and delivery included",
    "excluding items sold by North Supply and excluding Pine models",
])
def test_seller_exception_stops_at_an_independent_constraint(clause):
    goal = f"Find two fountains {clause}."
    request = purchase_request(goal)
    assert not request.unresolved
    assert request.criteria.excluded_sellers == ("north supply",)
    if "capacity" in clause:
        assert request.criteria.measurements[0].label == "capacity"
    if "stock" in clause:
        assert request.stock
    if "Ridge" in clause:
        assert request.criteria.brand == "ridge"
    if "Pine" in clause:
        assert request.criteria.exclusions == ("pine",)


@pytest.mark.parametrize("clause", [
    "excluding items sold by North Supply or South Station",
    "excluding items sold by North Supply and South Station and Rain House",
    "excluding the merchant North Supply, South Station and Rain House",
    "sold by North Supply and South Station",
    "sold by North Supply, excluding Rain House and South Station",
    "excluding the seller North Supply and the brand Ridge",
    "excluding items sold by North Supply and Ridge models",
    "excluding items sold by North Supply and",
])
async def test_unresolved_seller_list_cannot_claim_the_first_merchant_alone(clause):
    goal = f"Find two fountains under €55 each {clause}."
    request = purchase_request(goal)
    assert request.unresolved and request.inventory_scope() is None
    session = purchase(goal)
    add(session, 1, model="AB11", retailer="North Supply")
    add(session, 2, model="XY12", retailer="South Station")
    await assert_verdict(session, 0, False)
    assert not any(c["kind"] == "fact" for c in session.claims)
