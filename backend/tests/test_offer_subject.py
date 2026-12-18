"""The identity shared by offers is independent of the item category being requested."""
import pytest

from app.research.shopping_request import purchase_request
from test_research_memory import context, saved, turn
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("role,phrase,unit,condition", [
    ("vendors", "selling the same model of garden fountain", "sellers", None),
    ("stores", "that stock the same garden fountain model", "sellers", None),
    ("sellers", "offering the same model of a garden fountain", "sellers", None),
    ("sellers", "offering the same refurbished garden fountain", "sellers", "refurbished"),
    ("retailers", "selling garden fountains of the same model", "sellers", None),
    ("offers", "for the same model of used garden fountain", "offers", "used"),
    ("retailers", "carrying the exact same model of garden fountain", "sellers", None),
    ("offers", "for the identical garden fountain", "offers", None),
    ("stores", "that sell the same garden fountain", "sellers", None),
    ("offers", "for an identical garden fountain model", "offers", None),
    ("prices", "for the same new garden fountain model", "offers", "new"),
    ("garden fountain vendors", "offering the same model", "sellers", None),
])
def test_role_and_subject_survive_an_identity_constraint_and_budget_revision(role, phrase, unit, condition):
    goal = f"Find two {role} {phrase} under €50 each."
    request = purchase_request(goal)
    assert request.same_product and request.minimum == 2 and request.unit == unit
    assert not request.unresolved and request.condition == condition
    assert request.subject == ("garden", "fountain")
    assert purchase_request(request.inventory_scope()) == request
    prior = turn("first", goal, country=None, memory=saved(context(goal, [])))
    revision = context("Raise my budget to €55.", [prior])
    assert purchase_request(revision["constraints"]) == request


@pytest.mark.parametrize("phrase", ["the same model", "the same product", "the same item"])
def test_identity_without_a_subject_remains_untyped(phrase):
    request = purchase_request(f"Find two offers for {phrase} under €50.")
    assert request.same_product and request.unit == "offers"
    assert not request.subject and not request.unresolved


@pytest.mark.parametrize("phrase", ["the same price", "the same model of the", "the same model of a"])
def test_ambiguous_identity_obligations_cannot_establish_eligibility(phrase):
    request = purchase_request(f"Find two offers for {phrase} under €50.")
    assert request.unresolved and request.inventory_scope() is None


@pytest.mark.parametrize("role,relation,unit", [
    ("different sellers", "offering", "sellers"),
    ("retailers", "that sell", "sellers"),
    ("offers", "for", "offers"),
])
@pytest.mark.parametrize("first,second,count", [
    ("garden fountain", "garden fountain", 2),
    ("garden fountain", "patio heater", 1),
    ("patio heater", "patio heater", 0),
    ("attachment for garden fountains", "garden fountain cover", 0),
])
async def test_common_model_cannot_substitute_for_an_observed_product_subject(role, relation, unit, first, second, count):
    session = purchase(f"Find two {role} {relation} the same model of garden fountain under €50 each.")
    for index, item in enumerate((first, second), 1):
        add(session, index, name="Riverside " + item, brand="Riverside", model="V18")
    await assert_verdict(session, count, count == 2, unit=unit)
    assert all("patio heater" not in c["text"] for c in session.claims if c["kind"] == "fact")


@pytest.mark.parametrize("changes,count", [
    ({"brand": "RIVER-SIDE.", "model": "V-18"}, 2),
    ({"model": "V19"}, 1),
    ({"brand": "Hillcrest"}, 1),
    ({"retailer": "WHARF DEPOT."}, 1),
    ({"condition": "NewCondition"}, 1),
])
async def test_product_seller_and_condition_evidence_are_all_required(changes, count):
    session = purchase("Find two vendors offering the same model of used garden fountain under €50 each.")
    base = dict(name="Riverside garden fountain", brand="Riverside", model="V18", condition="UsedCondition")
    add(session, 1, retailer="Wharf Depot", **base)
    add(session, 2, **{**base, "retailer": "Studio Marketplace", **changes})
    await assert_verdict(session, count, count == 2, unit="sellers")


def test_same_model_constraint_does_not_displace_explicitly_disjoint_item_types():
    goal = "Find two garden fountain sellers offering the same model of patio heater under €50."
    request = purchase_request(goal)
    assert request.unresolved and request.inventory_scope() is None


@pytest.mark.parametrize("question", [
    "Find available Willow Rise patio heaters in stock.",
    "Find available Willow Rise patio heaters.",
    "Find out what the Willow Rise patio heater costs.",
    "What does the Willow Rise patio heater cost?",
    "How much does a Willow Rise patio heater cost?",
    "Tell me what the Willow Rise patio heater costs.",
])
async def test_availability_and_price_questions_keep_the_named_product(question):
    request = purchase_request(question)
    assert request.subject == ("willow", "rise", "patio", "heater")
    assert not request.unresolved
    session = purchase(question)
    add(session, 1, name="Willow Brook patio heater", model="Brook")
    add(session, 2, name="Willow Rise patio heater", model="Rise")
    await assert_verdict(session, 1, False)
    assert "independent_factual_sources" in session.evidence_graph["objective_checks"]["missing"]
    assert all("Brook" not in c["text"] for c in session.claims if c["kind"] == "fact")
    assert any("Rise" in c["text"] for c in session.claims if c["kind"] == "fact")


@pytest.mark.parametrize("qualifier", ["sold by", "offered by", "listed by", "from retailer"])
@pytest.mark.parametrize("seller,credited", [("STONE MARKET.", 1), ("Stone Marketplace", 0)])
async def test_explicit_seller_constraint_is_independent_of_the_product_and_survives_repricing(qualifier, seller, credited):
    goal = f"Find Willow Rise patio heaters {qualifier} Stone Market under €60."
    request = purchase_request(goal)
    assert request.subject == ("willow", "rise", "patio", "heater")
    assert purchase_request(request.inventory_scope()) == request
    session = purchase(goal)
    for i, shop in enumerate(("Other Market", seller), 1):
        add(session, i, name="Willow Rise patio heater", model="Rise", retailer=shop)
    await assert_verdict(session, credited, False)
    retained = session.evidence_graph["objective_checks"]["shopping"]["evidence_ids"]
    assert [p["retailer"] for p in session.products if p["evidence_id"] in retained] == ([seller] if credited else [])
    prior = turn("first", goal, country=None, memory=saved(context(goal, [])))
    revised = context("Raise my budget to €65.", [prior])
    assert purchase_request(revised["constraints"]) == request


async def test_available_is_an_inventory_requirement():
    session = purchase("Find available Willow Rise patio heaters.")
    add(session, 1, name="Willow Rise patio heater", stock="PreOrder")
    add(session, 2, name="Willow Rise patio heater", stock="")
    await assert_verdict(session, 0, False)


@pytest.mark.parametrize("seller", ["different sellers", "two different stores", "distinct retailers"])
async def test_merchant_distribution_is_not_a_literal_seller_name(seller):
    goal = f"Find two garden fountains sold by {seller} under €50 each."
    request = purchase_request(goal)
    assert request.separate_sellers and not request.criteria.seller
    session = purchase(goal)
    add(session, 1, name="Opal garden fountain", retailer="River House")
    add(session, 2, name="Willow garden fountain", model="V21", retailer="Warren")
    await assert_verdict(session, 2, True)


def test_role_word_inside_an_explicit_merchant_name_is_preserved():
    request = purchase_request("Find willow panels sold by Store North.")
    assert request.criteria.seller == "store north"
