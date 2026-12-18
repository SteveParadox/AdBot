"""A manufacturer or model mismatch cannot supply independent factual support."""
from copy import deepcopy
import time

import pytest

from app.research.contracts import Mode
from app.research.publication import publishable
from app.research.synthesis import report_markdown
from test_shopping_verification import add, assert_verdict, purchase, runner


@pytest.mark.parametrize("count", ["one", "exactly one"])
@pytest.mark.parametrize("category", ["fountain", "product"])
@pytest.mark.parametrize("clause", ["from the Valley brand", "excluding Oak models", "excluding AC99 models"])
async def test_merchant_for_an_excluded_product_cannot_supply_independent_support(count, category, clause):
    session = purchase(f"Find {count} {category} {clause} under €50.")
    add(session, 1, model="AB27", name="Valley fountain", brand="Valley")
    add(session, 2, model="AC99", name="Oak fountain", brand="Oak")
    await assert_verdict(session, 1, False)
    assert "independent_factual_sources" in session.evidence_graph["objective_checks"]["missing"]
    facts = [c["text"] for c in session.claims if c["kind"] == "fact"]
    assert len(facts) == 1 and "AB27" in facts[0]
    assert any("AC99" in item["quote"] for item in session.evidence.values())


@pytest.mark.parametrize("clause", ["from the Valley brand", "excluding Oak models", "excluding AC99 models"])
@pytest.mark.parametrize("price", ["35", "79"])
async def test_matching_alternative_still_supplies_context_after_display_limit(clause, price):
    session = purchase(f"Find exactly one fountain {clause} under €50.")
    add(session, 1, model="AB27", price="31", name="Valley fountain", brand="Valley")
    add(session, 2, model="HF33", price=price, name="Valley fountain", brand="Valley")
    await assert_verdict(session, 1, True)
    assert len(session.products) == 1
    assert len([c for c in session.claims if c["kind"] == "fact"]) == 2


@pytest.mark.parametrize("clause", ["from the Valley brand", "excluding Oak models"])
async def test_missing_manufacturer_cannot_establish_identity(clause):
    session = purchase(f"Find one fountain {clause} under €50.")
    add(session, 1, model="AB27", name="Valley fountain", brand="Valley")
    add(session, 2, model="HF33", name="Hill fountain", brand="")
    await assert_verdict(session, 1, False)


@pytest.mark.parametrize("clause", ["from the Valley brand", "excluding Oak models", "excluding AC99 models"])
async def test_hidden_disallowed_product_cannot_be_reintroduced_at_publication(clause):
    session = purchase(f"Find exactly one fountain {clause} under €50.")
    add(session, 1, model="AB27", name="Valley fountain", brand="Valley")
    add(session, 2, model="HF33", name="Valley fountain", brand="Valley")
    add(session, 3, model="AC99", name="Oak fountain", brand="Oak")
    incompatible = deepcopy(session.claims[-1])
    result = await session.run()
    assert result["verification"]["outcome"] == "verified_complete"
    assert len(result["products"]) == 1
    assert publishable(runner(session, result), time.time())
    # Exercise the final guard separately from the initial claim filter.
    changed = deepcopy(result)
    changed["claims"] = [c for c in changed["claims"] if c != incompatible] + [incompatible]
    changed["answer"] = report_markdown(changed["claims"], session.evidence, session.sources, Mode.SHOPPING)
    assert not publishable(runner(session, changed), time.time())
