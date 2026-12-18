"""Alternative purchase wording, unit composition and seller-to-item assignments."""

from random import Random

import pytest

from app.research.evidence import rank_products
from app.research.shopping_request import distinct, purchase_request
from test_research_memory import context, saved, turn
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("text,unit,count", [
    ("Find 2 stores selling paper cutters below €40", "sellers", 2),
    ("Locate at least three shops that carry paper cutters", "sellers", 3),
    ("Recommend two vendors supplying paper cutters", "sellers", 2),
    ("Find four suppliers of paper cutters", "sellers", 4),
    ("Show two dealers who sell paper cutters in London", "sellers", 2),
    ("Get me five different offers for paper cutters below €40", "offers", 5),
    ("Show at least two prices for a paper cutter", "offers", 2),
    ("Find two in-stock paper cutters under €40", "products", 2),
    ("Get me at least 2 different paper cutters for under €50", "products", 2),
    ("Find two paper cutters priced below €500 from different stores", "products", 2),
    ("Give me two recommendations for paper cutters", "products", 2),
    ("Find 2 paper cutter models for less than €300", "products", 2),
    ("Find two paper cutters up to €500 in Europe", "products", 2),
])
def test_inventory_unit_and_target_do_not_depend_on_modifier_order(text, unit, count):
    request = purchase_request(text)
    assert (request.minimum, request.unit, request.subject) == (count, unit, ("paper", "cutter"))
    assert not request.unresolved


@pytest.mark.parametrize("question,limit,expected", [
    ("List two vendors selling fountains at most €70", "60", True),
    ("List two vendors selling fountains at most €70", "80", False),
    ("Get me two in-stock fountains for less than €60", "55", True),
    ("Get me two in-stock fountains for less than €60", "65", False),
    ("List two shops that sell a fountain under €50", "48", True),
    ("List two shops that sell a fountain under €50", "52", False),
])
async def test_subordinate_product_clauses_keep_the_original_unit(question, limit, expected):
    session = purchase(question)
    add(session, 1, retailer="Hill House")
    add(session, 2, model="A9", retailer="West Yard", price=limit)
    unit = "products" if "in-stock" in question else "sellers"
    await assert_verdict(session, 2 if expected else 1, expected, unit=unit)


@pytest.mark.parametrize("kind", ["sellers", "offers"])
async def test_the_same_model_requires_a_common_witness(kind):
    session = purchase(f"Find 2 {kind} for the same model under €50")
    add(session, 1)
    add(session, 2, model="V3")
    await assert_verdict(session, 1, False, unit=kind)


def test_distinct_pairs_can_require_reassignment():
    session = purchase("Find 2 fountains under €50 from different sellers")
    add(session, 1, model="A", retailer="Shop One", price="10")
    add(session, 2, model="B", retailer="Shop One", price="11")
    add(session, 3, model="A", retailer="Shop Two", price="15")
    request = purchase_request(session.question.question)
    ranked = rank_products(session.products, session.question.question)
    selected = distinct(request, ranked)
    assert {(p["model"], p["retailer"]) for p in selected} == {("A", "Shop Two"), ("B", "Shop One")}


def test_ranked_duplicates_do_not_consume_the_observation_window():
    session = purchase("Find 2 fountains below €90")
    add(session, 1)
    first = session.products[0]
    repeated = [{**first, "url": f"https://market{i}.org/show", "retailer": f"Shop {i}"} for i in range(50)]
    second = {**first, "model": "A77", "price": "70"}
    ranked = rank_products([*repeated, second], session.question.question)
    assert len(ranked) == 20
    assert [p["model"] for p in ranked[:2]] == ["R28", "A77"]


def test_distributed_or_disjoint_groups_cannot_be_verified_by_one_total():
    for text in ("Find two clocks and three umbrellas", "Find two clocks per seller",
                 "Find one item from each of three stores"):
        assert purchase_request(text).unresolved


@pytest.mark.parametrize("prompt,subject", [
    ("Find optical clocks under £100.", ("optical", "clock")),
    ("Please show me lanterns priced below £50.", ("lantern",)),
    ("List the best drafting tables from UK merchants.", ("drafting", "table")),
    ("Recommend vendors selling garden shears near me.", ("garden", "shear")),
    ("Find a list of mechanical pencils that cost at most £10.", ("mechanical", "pencil")),
])
def test_unspecified_quantity_still_has_a_product_scope(prompt, subject):
    assert purchase_request(prompt).subject == subject


@pytest.mark.parametrize("observed,valid", [
    ("Valley fountain R28", True),
    ("Valley fountain R29", False),
    ("Replacement head for a fountain", False),
    ("Controls compatible with Valley fountain", False),
    ("Valley non-fountain", False),
    ("Valley fountain LED controller", False),
    ("Valley stone fountain", True),
])
async def test_unquantified_object_cannot_use_an_incidental_or_unrelated_mention(observed, valid):
    session = purchase("Find fountains under €50.")
    add(session, 1, name=observed)
    add(session, 2, name=observed)
    await assert_verdict(session, int(valid), valid)


@pytest.mark.parametrize("brands,count", [
    (("Orchard", ""), 1),
    (("", "Orchard"), 1),
    (("Orchard", "Heath"), 2),
    (("Orchard", "Heath", ""), 2),
])
async def test_unknown_brand_cannot_create_an_extra_product_or_merge_two_known_brands(brands, count):
    session = purchase("Find two fountains below €50.")
    for index, brand in enumerate(brands):
        add(session, index, brand=brand)
    await assert_verdict(session, count, count == 2)


async def test_weak_title_match_alone_cannot_prove_a_common_model():
    session = purchase("Find 2 offers for the same model under €50.")
    add(session, 1, model="", claim="The Valley fountain ships from the mainland supplier.")
    add(session, 2, model="", claim="The Valley fountain is supplied with free installation.")
    await assert_verdict(session, 0, False, unit="offers")


def test_disputed_price_does_not_signal_early_discovery_completion():
    session = purchase("Find two fountains below €50.")
    name = "Valley Exposition Art Nouveau fountain"
    add(session, 0, name=name, model="S3", claim=f"The {name} costs €96.")
    for index in range(1, 6):
        add(session, index)
    assert not session.sufficient()


async def test_equal_price_assignments_do_not_alternate_at_recovery_and_publication():
    session = purchase("Find 2 fountains below €50 from different sellers.")
    for index, (model, retailer) in enumerate(("AD", "AE", "BF", "CD", "CE")):
        add(session, index, model=model, retailer=retailer)
    await assert_verdict(session, 3, True)


def test_ranking_fixed_point_with_ties_and_bounded_candidate_window():
    rng = Random(34033)
    session = purchase("Find two fountains below €50.")
    add(session, 1)
    offer = session.products[0]
    changed = 0
    for _ in range(250):
        models, shops = rng.randint(2, 6), rng.randint(2, 8)
        products = [{**offer, "price": str(rng.choice([22, 24, 25])),
                     "model": f"M{rng.randint(1, models)}", "retailer": f"S{rng.randint(1, shops)}",
                     "url": f"https://shop.example.org/offer/{i}", "evidence_id": f"offer{i}"}
                    for i in range(rng.randint(4, 26))]
        question = f"Find {rng.randint(2, 6)} fountains under €40 from different sellers"
        ranked = rank_products(products, question)
        assert len(ranked) <= 20
        changed += ranked != rank_products([p.copy() for p in ranked], question)
    assert changed == 0


@pytest.mark.parametrize("word,condition,expected", [
    ("used", "NewCondition", 0),
    ("used", "UsedCondition", 2),
    ("new", "", 0),
    ("refurbished", "UsedCondition", 0),
    ("refurbished", "RefurbishedCondition", 2),
    ("second-hand", "UsedCondition", 2),
])
@pytest.mark.parametrize("unit", ["products", "sellers"])
async def test_user_condition_is_a_hard_filter_on_every_counted_unit(word, condition, expected, unit):
    head = "two vendors selling" if unit == "sellers" else "two"
    session = purchase(f"Find {head} {word} fountains under €50.")
    add(session, 1, condition=condition)
    add(session, 2, model="T77", condition=condition)
    await assert_verdict(session, expected, expected == 2, unit=unit)
    assert all((p["suitability"]["status"] == "met") == bool(expected) for p in session.products)


@pytest.mark.parametrize("goal", [
    "Find two used fountains below €60.",
    "Show exactly 3 vendors selling fountains under €60.",
    "Find two in-stock fountains from different sellers up to €60.",
    "Compare 3 offers for the same model below €60.",
])
def test_budget_only_revisions_keep_typed_inventory_goals_across_turns(goal):
    first = turn("a", goal, country=None, memory=saved(context(goal, [])))
    first["answer"] = "Find 999 bathtubs under SEK 100."
    first["products"] = [{"name": "Find nine drains below €45"}]
    revision = "Change my budget to €44."
    updated = context(revision, [first])
    second = turn("b", revision, country=None, memory=saved(updated))
    for current in [updated, context("Lower the budget to under €40.", [second])]:
        assert purchase_request(current["constraints"]) == purchase_request(goal)
        assert all(word not in current["constraints"] for word in ["bathtubs", "drains", "60", "SEK"])


def test_new_request_overrides_old_budget_revision_scope():
    goal = "Find two new fountains below €60."
    original = turn("a", goal, country=None, memory=saved(context(goal, [])))
    change = "Change the budget to €30."
    latest = turn("b", change, country=None, memory=saved(context(change, [original])))
    current = context("Keep the budget but find one garden hose instead.", [latest])
    assert "fountain" not in current["constraints"]
