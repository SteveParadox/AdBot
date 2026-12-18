"""A bounded seller filter should never turn the user's exception into positive evidence."""
import pytest

from app.research.shopping_request import purchase_request
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("exception", [
    "except those offered by Stone Market",
    "other than those sold by Stone Market",
    "except for the ones supplied by Stone Market",
    "excluding any listings offered by Stone Market",
    "other than anything that is sold by Stone Market",
    "excluding those that are listed by Stone Market",
    "except those from the retailer Stone Market",
    "not through Stone Market",
    "not through the supplier Stone Market",
    "without any offers from the retailer Stone Market",
    "without items sold by Stone Market",
    "without using the supplier Stone Market",
    "avoid the seller Stone Market",
    "avoid any items sold by Stone Market",
    "avoiding offers listed by Stone Market",
    "avoid buying through Stone Market",
])
@pytest.mark.parametrize("postposed", [False, True])
async def test_user_exception_keeps_clear_polarity_across_clauses(exception, postposed):
    tail = "under €55 each"
    phrase = f"{tail} {exception}" if postposed else f"{exception} {tail}"
    goal = f"Find two fountains {phrase}."
    request = purchase_request(goal)
    assert not request.unresolved
    assert request.subject == ("fountain",)
    assert request.criteria.excluded_sellers == ("stone market",)
    assert not request.criteria.seller and not request.criteria.exclusions
    assert purchase_request(request.inventory_scope()) == request
    session = purchase(goal)
    add(session, 1, model="AZ10", retailer="Stone Market")
    add(session, 2, model="BY21", retailer="Rain House")
    await assert_verdict(session, 1, False)
    receipt = session.evidence_graph["objective_checks"]["shopping"]
    assert [p["model"] for p in session.products if p["evidence_id"] in receipt["evidence_ids"]] == ["BY21"]
    assert all("AZ10" not in c["text"] for c in session.claims if c["kind"] == "fact")


@pytest.mark.parametrize("clause", [
    "sold by Rain House, excluding Stone Market",
    "sold by Rain House but not Stone Market",
    "sold by Rain House, except Stone Market",
    "supplied by Rain House, without Stone Market",
    "offered by Rain House other than Stone Market",
    "listed by Rain House, avoid Stone Market",
])
async def test_adjacent_ellipsis_inherits_seller_role_instead_of_manufacturer(clause):
    goal = f"Find two fountains {clause} under €55 each."
    request = purchase_request(goal)
    assert not request.unresolved
    assert request.criteria.seller == "rain house"
    assert request.criteria.excluded_sellers == ("stone market",)
    assert not request.criteria.exclusions
    assert purchase_request(request.inventory_scope()) == request
    session = purchase(goal)
    add(session, 1, model="AZ10", brand="Stone Market", retailer="Rain House")
    add(session, 2, model="BY21", retailer="Rain House")
    await assert_verdict(session, 2, True)


@pytest.mark.parametrize("clause", [
    "sold by Rain House, excluding Rain House",
    "sold by Rain House or Stone Market",
    "not excluding items sold by Rain House",
    "without excluding the seller Rain House",
    "except for items not sold by Rain House",
    "excluding sellers Rain House or Stone Market",
    "avoid offers somehow supplied by Rain House",
    "sold by Rain House, not excluding Stone Market",
    "without Rain House",
    "avoid Rain House",
    "other than Rain House",
    "except Rain House",
    "not through",
    "excluding the seller",
])
async def test_unresolved_merchant_polarity_cannot_support_verified_work(clause):
    goal = f"Find two fountains under €55 each {clause}."
    request = purchase_request(goal)
    assert request.unresolved and request.inventory_scope() is None
    session = purchase(goal)
    add(session, 1, model="AZ10", retailer="Rain House")
    add(session, 2, model="BY21", retailer="Rain House")
    await assert_verdict(session, 0, False)
    assert not any(c["kind"] == "fact" for c in session.claims)


@pytest.mark.parametrize("clause", [
    "sold by Rain House, excluding the Stone Market brand",
    "sold by Rain House, excluding models made by Stone Market",
    "sold by Rain House, except Stone Market models",
])
def test_explicit_manufacturer_blocks_seller_inheritance(clause):
    parsed = purchase_request(f"Find two fountains {clause} under €55 each.")
    assert not parsed.unresolved
    assert parsed.criteria.seller == "rain house"
    assert not parsed.criteria.excluded_sellers and parsed.criteria.exclusions == ("stone market",)
