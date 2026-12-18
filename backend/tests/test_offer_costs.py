"""Intervals, combined price caps and delivery fees are different cost obligations."""
from copy import deepcopy
from decimal import Decimal
from itertools import combinations
import time
from types import SimpleNamespace

import pytest

from app.research.publication import publishable
from app.research.offer_costs import cheapest_assignment, pricing
from app.research.shopping_review import shopping_question
from test_research_memory import context, saved, turn
from test_shopping_verification import add, assert_verdict, purchase, runner


@pytest.mark.parametrize("constraint,prices,count", [
    ("priced above €20 but below €40", ("20", "39.99"), 1),
    ("priced above €20 but below €40", ("20.01", "39.99"), 2),
    ("priced above €20 but below €40", ("25", "40"), 1),
    ("priced at least €20 and at most €40", ("20", "40"), 2),
    ("priced no less than €20 and no more than €40", ("20", "40"), 2),
    ("priced between €20 and €40", ("20", "40"), 2),
    ("priced between €20 and €40", ("21", "40.01"), 1),
    ("priced under €40 and over €20", ("20", "25"), 1),
    ("priced above €20 and under €20", ("20", "20.01"), 0),
    ("above €20 and under €40", ("20.000001", "39.999999"), 2),
    ("over €20 and under €40", ("20", "39.999999"), 1),
    ("more than €20 but less than €40", ("20.01", "39.99"), 2),
    ("between €20 and €40", ("20", "40"), 2),
    ("priced between €20 and £40", ("20", "30"), 0),
])
async def test_both_price_edges_apply_to_each_item(constraint, prices, count):
    session = purchase(f"Find two fountains {constraint} each.")
    add(session, 1, price=prices[0])
    add(session, 2, model="M51", price=prices[1])
    await assert_verdict(session, count, count == 2)


@pytest.mark.parametrize("constraint,prices,count", [
    ("with a combined cost under €70", ("20.01", "49.99"), 1),
    ("with a combined price at most €70", ("20.01", "49.99"), 2),
    ("under €70 in total", ("34.99", "35"), 2),
    ("under €70 in total", ("35", "36"), 1),
    ("with a total budget of €70", ("35", "35"), 2),
    ("for up to €70 altogether", ("35", "35.01"), 1),
    ("under €70 together", ("33", "37"), 1),
    ("under €70 combined", ("33", "37"), 1),
    ("under €70 for the pair", ("33", "37"), 1),
    ("under 70 EUR total", ("33", "37"), 1),
    ("under €70 between them", ("33", "37"), 1),
    ("at most €70 combined", ("33", "37"), 2),
    ("under €70 together", ("33", "36.99"), 2),
    ("up to €70 for the pair", ("33", "37"), 2),
])
async def test_order_limit_binds_to_the_exact_set_of_distinct_witnesses(constraint, prices, count):
    session = purchase(f"Find two fountains {constraint}.")
    add(session, 1, price=prices[0])
    add(session, 2, model="M51", price=prices[1])
    await assert_verdict(session, count, count == 2)
    receipt = session.evidence_graph["objective_checks"]["shopping"]
    chosen = [p for p in session.products if p["evidence_id"] in receipt["evidence_ids"]]
    assert Decimal(receipt["selected_total"]["amount"]) == sum(Decimal(p["price"]) for p in chosen)
    assert receipt["selected_total"]["currency"] == "EUR"


async def test_cheaper_duplicate_seller_cannot_displace_second_qualifying_product():
    session = purchase("Find two fountains with a combined price below €55.")
    add(session, 1, price="36")
    add(session, 2, price="20")
    add(session, 3, model="M51", price="34")
    await assert_verdict(session, 2, True)


@pytest.mark.parametrize("budget,count,total", [("50", 2, 40), ("39", 1, 10)])
async def test_combined_limit_uses_cheapest_feasible_distinct_seller_assignment(budget, count, total):
    session = purchase(f"Find two fountains from different sellers with a total budget of €{budget}.")
    for index, (seller, model, price) in enumerate([
            ("Amber", "F-10", "10"), ("Hazel", "F-10", "45"),
            ("Amber", "F-17", "20"), ("Hazel", "F-17", "30")], 1):
        add(session, index, model=model, retailer=seller, price=price)
    await assert_verdict(session, count, count == 2)
    receipt = session.evidence_graph["objective_checks"]["shopping"]
    assert Decimal(receipt["selected_total"]["amount"]) == total


def test_bounded_matching_agrees_with_exhaustive_small_baskets():
    # Enumerate every sparse subgraph of a 3 × 3 retailer inventory.
    # The grading rule independently enumerates admissible baskets.
    edges = [(i // 3, i % 3, price) for i, price in enumerate((6, 8, 21, 5, 11, 13, 7, 4, 11))]
    request = SimpleNamespace(minimum=3, unit="products")
    for mask in range(1 << len(edges)):
        graph, observed = {}, []
        for bit, edge in enumerate(edges):
            if mask & (1 << bit):
                row, column, price = edge
                graph.setdefault(row, {})[column] = {
                    "key": edge, "currency": "EUR",
                    "purchase_cost": {"amount": str(price), "upper": "26", "currency": "EUR",
                                      "strict": True, "combined": True},
                }
                observed.append(edge)
        feasible = [(0, 0)]
        for size in range(1, 4):
            for subset in combinations(observed, size):
                rows, columns, prices = zip(*subset, strict=True)
                if len(set(rows)) == len(set(columns)) == size and sum(prices) < 26:
                    feasible.append((-size, sum(prices)))
        chosen = [r["key"] for r in cheapest_assignment(request, graph)]
        assert len({r[0] for r in chosen}) == len({r[1] for r in chosen}) == len(chosen)
        assert (-len(chosen), sum(r[2] for r in chosen)) == min(feasible)


@pytest.mark.parametrize("rate,count", [
    ({"value": "3.99", "currency": "GBP"}, 2),
    ({"value": "4.00", "currency": "GBP"}, 1),
    ({"value": "0", "currency": "GBP"}, 2),
    ({"value": "3", "currency": "USD"}, 1),
    ({"value": "-2", "currency": "GBP"}, 1),
    ({"value": "0"}, 1),
    (None, 1),
])
async def test_shipping_inclusive_ceiling_needs_known_shipping_for_both_offers(rate, count):
    session = purchase("Find two fountains in the UK under £40 each including shipping.")
    add(session, 1, currency="GBP", destination="GB", price="33", shipping_rate={"value": "2", "currency": "GBP"})
    add(session, 2, currency="GBP", destination="GB", price="36", model="M51", shipping_rate=rate)
    await assert_verdict(session, count, count == 2)


@pytest.mark.parametrize("request_cost,restriction,count", [
    ("", {"doesNotShip": True}, 1),
    ("including delivery", {"doesNotShip": True}, 1),
    ("including delivery", {"doesNotShip": False}, 2),
    ("with free shipping", {"name": "Free shipping", "eligibleTransactionVolume": {"minValue": 100}}, 1),
    ("with free shipping", {"name": "Free shipping"}, 2),
])
async def test_delivery_destination_and_fee_restrictions_do_not_supply_positive_evidence(request_cost, restriction, count):
    session = purchase(f"Find two fountains in the UK under £40 each {request_cost}.")
    free = {"value": "0", "currency": "GBP"}
    add(session, 1, currency="GBP", destination="GB", price="33", shipping_rate=free)
    add(session, 2, currency="GBP", destination="GB", price="36", model="M51",
        shipping_rate=None if "name" in restriction else free, shipping_constraints=restriction)
    await assert_verdict(session, count, count == 2)


@pytest.mark.parametrize("basis", ["after shipping", "after delivery fees", "including all postage charges",
                                   "with freight included", "inclusive of delivery"])
@pytest.mark.parametrize("price,count", [("37", 1), ("36.99", 2)])
async def test_cost_basis_preserves_the_strict_boundary_after_fees(basis, price, count):
    session = purchase(f"Find two fountains in the UK for less than £40 each {basis}.")
    add(session, 1, currency="GBP", destination="GB", price="33", shipping_rate={"value": "2", "currency": "GBP"})
    add(session, 2, currency="GBP", destination="GB", price=price, model="M51",
        shipping_rate={"value": "3", "currency": "GBP"})
    await assert_verdict(session, count, count == 2)


async def test_freight_binds_to_the_exact_observation_and_the_order_total():
    session = purchase("Find two fountains in the UK for under £75 in total including delivery.")
    add(session, 1, currency="GBP", destination="GB", price="33", shipping_rate={"value": "2", "currency": "GBP"})
    add(session, 2, currency="GBP", destination="GB", price="36", model="M51",
        shipping_rate={"value": "3", "currency": "GBP"})
    result = await session.run()
    assert result["quality"] == "complete"
    receipt = result["verification"]["shopping"]
    assert Decimal(receipt["selected_total"]["amount"]) == 74
    assert publishable(runner(session, result), time.time())
    changed = deepcopy(result)
    changed["products"][0]["shipping_rate"]["value"] = "0"
    assert not publishable(runner(session, changed), time.time())
    receipt["selected_total"]["amount"] = "72"
    assert not publishable(runner(session, result), time.time())


@pytest.mark.parametrize("original,combined,lower,shipping", [
    ("priced above £12 and under £40 each", False, "12", ""),
    ("with a combined price under £40", True, None, ""),
    ("under £40 each including shipping", False, None, "include"),
    ("under £40 with free shipping", False, None, "free"),
])
def test_budget_only_revision_keeps_cost_basis(original, combined, lower, shipping):
    goal = f"Find two fountains {original}."
    start = context(goal, [], country="GB")
    prior = turn("first", goal, country="GB", memory=saved(start))
    change = "Change my budget to under £35."
    active = context(change, [prior])
    assert not active["unresolved"]
    effective = shopping_question(change, active, "follow_up")
    terms = pricing(effective, "GB")
    assert terms.upper.strict and terms.upper.value == 35
    assert (terms.combined, terms.freight) == (combined, shipping)
    assert (str(terms.lower.value) if terms.lower else None) == lower
