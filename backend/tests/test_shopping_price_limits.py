"""Monetary constraints are relations, independent of list length and specs."""

from decimal import Decimal

import pytest

from app.research.evidence import rank_products
from app.research.contracts import Mode, Question, route
from app.research.shopping import budget_constraint
from test_research_memory import context, saved, turn


def observed(price, currency="GBP"):
    return dict(url="https://retail.example.org/stock", retailer="Shop", name="Alpine", model="V1", gtin="",
                variant={}, specifications={}, price=price, currency=currency, availability=None)


@pytest.mark.parametrize("operator,expected", [
    ("under", False), ("below", False), ("less than", False), ("cheaper than", False), ("<", False),
    ("up to", True), ("at most", True), ("no more than", True), ("maximum", True), ("budget of", True),
    ("<=", True), ("≤", True), ("within", True), ("not exceeding", True),
])
def test_exact_monetary_boundary(operator, expected):
    query = f"Find lamps {operator} £9.75 in the UK"
    for price, valid in [("9.74", True), ("9.75", expected), ("9.76", False)]:
        p = rank_products([observed(price)], query)[0]
        assert p["budget_requested"] and p["within_budget"] is valid


@pytest.mark.parametrize("ending", [".", ", please", ", in the UK.", "?", "!", "; in London.", ""])
@pytest.mark.parametrize("limit", ["£12,500.25", "GBP 12500.25", "12,500.25 GBP"])
def test_terminal_punctuation_does_not_drop_or_round_budget(limit, ending):
    assert budget_constraint(f"Price under {limit}{ending}") == (True, ("GBP", Decimal("12500.25")))


@pytest.mark.parametrize("limit", ["£12,50", "£1.200.10", "£0", "£1,201.2.6", "£10 EUR", "$10 GBP",
                                   "ABC 420", "£10 per month", "£20,000,00", "£15 or under €12"])
def test_ambiguous_ceiling_cannot_qualify_a_purchase(limit):
    assert budget_constraint("Find lamps under " + limit) == (True, None)


@pytest.mark.parametrize("spec", ["8 GB", "64 GiB", "10 kg", "144 Hz", "16 inches", "8 hours"])
def test_non_monetary_limits_remain_separate(spec):
    assert budget_constraint("Find devices under " + spec, "GB") == (False, None)
    assert budget_constraint("Find devices under " + spec + " and below £300.", "GB") == (
        True, ("GBP", Decimal("300")))


@pytest.mark.parametrize("change,expected", [
    ("Keep my budget", False), ("Change my budget to £30", True), ("Change my budget to under £30", False),
    ("Keep the budget, but show red ones", False),
])
def test_follow_up_preserves_or_explicitly_revises_price_relation(change, expected):
    first = "Find lamps under £30 in the UK."
    prior = turn("old", first, country="GB", memory=saved(context(first, [], country="GB")))
    current = context(change, [prior])
    assert current["slots"]["budget"] == ["GBP", "30"]
    assert rank_products([observed("30")], current["constraints"], "GB")[0]["within_budget"] is expected


def test_follow_up_removal_drops_the_bound_and_strictness():
    first = "Find lamps under £30 in the UK."
    prior = turn("old", first, country="GB", memory=saved(context(first, [], country="GB")))
    updated = context("Drop the budget", [prior])
    assert "budget" not in updated["slots"]
    assert "budget_strict" not in updated["slots"]
    assert budget_constraint(updated["constraints"]) == (False, None)


@pytest.mark.parametrize("amount,expected", [
    ("45 dollars", "USD"), ("300 naira", "NGN"), ("4.75 euros", "EUR"),
    ("30 British pounds", "GBP"), ("500 USD", "USD"), ("5000.00", None), ("300 XYZ", None),
])
def test_bare_or_explicit_money_is_not_an_unlimited_purchase(amount, expected):
    requested, ceiling = budget_constraint("Buy a clock below " + amount + ".")
    assert requested
    assert (ceiling and ceiling[0]) == expected


@pytest.mark.parametrize("item", [
    "Find three camping kits up to EUR 150 each.",
    "Show me cooking pans at most £30.",
    "Recommend headphones below 50 USD",
    "Compare two tablets no more than $450",
])
def test_purchase_objective_with_explicit_budget_uses_shopping_validator(item):
    assert route(Question(question=item), [])[1] == Mode.SHOPPING
    assert route(Question(question=item, mode=Mode.QUICK), [])[1] == Mode.QUICK


@pytest.mark.parametrize("text", [
    "Calculate the percentage below $600.",
    "Find up to three independent articles.",
    "Find collections below 400 GB.",
    "Find a report on the £500 fine.",
])
def test_non_purchase_questions_are_not_routed_solely_on_numbers(text):
    assert route(Question(question=text), [])[1] != Mode.SHOPPING


@pytest.mark.parametrize("limit", [
    "less than or equal to £9.75", "not more than 9.75 GBP", "not to exceed GBP 9.75",
    "with a maximum price of £9.75", "with a budget of £9.75", "budget is £9.75",
    "for £9.75 or less", "for GBP 9.75 at most", "for 9.75 GBP maximum",
    "for 9.75 British pounds or lower", "under £9.76 per item", "up to £9.75 per unit",
])
def test_equivalent_phrases_preserve_the_purchase_ceiling(limit):
    for observed_amount, valid in [("9.75", True), ("9.76", False)]:
        item = rank_products([observed(observed_amount)], "Find two lamps " + limit)[0]
        assert item["budget_requested"] and item["within_budget"] is valid


@pytest.mark.parametrize("limit", [
    "priced between €18 and €20", "costing over €18", "under £25 and above £15",
    "with a budget of at least £15", "for a combined budget of £15", "for £15 in total",
    "under £100 for both", "under £900 plus 20 EUR", "below £20 or $10",
    "under £25–£40", "at least 99 GBP", "under ¥1000", "for £50",
])
def test_unhandled_price_relations_are_not_treated_as_unconstrained(limit):
    item = rank_products([observed("1")], "Find two lamps " + limit)[0]
    assert item["budget_requested"] and item["within_budget"] is None


@pytest.mark.parametrize("prompt", [
    "Find up to 3 lamps", "Return five or fewer items", "Find 3 lamps in a 2 metre box",
    "Find 3 pumps at most 5 kg each", "The shelf holds 3 or fewer units.",
])
def test_unrelated_numbers_do_not_set_a_budget(prompt):
    assert budget_constraint(prompt, "GB") == (False, None)


@pytest.mark.parametrize("text", [
    "Find two clocks below €10 or $10.", "List camping kits under €45 per month.",
    "Find a ruler with a budget of £9,50.",
])
def test_ambiguous_currency_limit_stays_on_the_purchase_verification_path(text):
    assert route(Question(question=text), [])[1] == Mode.SHOPPING
