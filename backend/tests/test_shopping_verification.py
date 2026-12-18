"""Exercise real retrieval, final claim review and resume with network-free observations."""

import asyncio
from copy import deepcopy
import json
import time
from types import SimpleNamespace

import pytest

from app.agent.review_protocol import digest
from app.research.checkpoint import freeze
from app.research.contracts import Mode, Question, budget_for, route
from app.research.memory import build_context
from app.research.publication import publishable
from app.research.retrieval import Response, extract
from app.research.search import Hit
from app.research.service import Research
from app.research.synthesis import report_markdown
from test_research_memory import context, saved, turn as conversation_turn
from test_research_objective import engine


def purchase(question):
    session = engine(question, mode=Mode.SHOPPING)
    session.search_done = session.synthesis_done = True
    return session


def add(session, index, model="R28", price="45.50", *, retailer=None, stock="InStock", currency="EUR",
        name="Valley fountain", brand="Valley", gtin="", claim=None, condition="NewCondition", link=None,
        destination=None, shipping_rate=None, specifications=None, shipping_constraints=None):
    """One observed product and one independently quotable observation."""
    host = f"merchant{index}.org"
    url = f"https://{host}/details"
    data = {
        "@type": "Product", "name": name, "model": model, "brand": brand, "sku": f"SKU-{index}",
        "gtin": gtin, "offers": {"@type": "Offer", "price": price, "priceCurrency": currency,
                                "availability": stock, "itemCondition": condition},
    }
    if retailer:
        data["offers"]["seller"] = {"name": retailer}
    if link:
        data["offers"]["url"] = link
    if destination or shipping_rate or shipping_constraints:
        details = data["offers"]["shippingDetails"] = {}
        if destination:
            details["shippingDestination"] = {"addressCountry": destination}
        if shipping_rate:
            details["shippingRate"] = shipping_rate
        if shipping_constraints:
            details.update(shipping_constraints)
    if specifications:
        data["additionalProperty"] = [{"name": key, "value": value} for key, value in specifications.items()]
    if claim is None:
        claim = f"The {name} comes in the {model} configuration from supplier {index}."
    body = f'<title>{name}</title><p>{claim}</p><script type="application/ld+json">{json.dumps(data)}</script>'
    doc = extract(Response(url, body.encode(), "text/html", "utf-8", {}), True)
    hit = Hit(name, url, url, "", "synthetic", host, None, time.time(), index, "text/html", {},
              "fountain supplier store company")
    session.collect_source(hit, doc)
    reference = next(k for k, r in session.evidence.items() if r["quote"] == claim and r["source_url"] == url)
    session.claims.append({"text": claim, "kind": "fact", "evidence": [reference]})


def runner(session, result):
    return SimpleNamespace(result=result, result_digest=digest(result), mode=Mode.SHOPPING,
                           context=session.context, question=session.question, intent=session.intent)


async def assert_verdict(session, count, complete, *, unit="products"):
    checkpoint = freeze(session)
    for turn in (session, engine(session.question.question, mode=Mode.SHOPPING, saved=checkpoint)):
        if turn is not session:
            assert turn.resumed
        result = await turn.run()
        assert (result["quality"] == "complete") is complete, result["notes"]
        verification = result["verification"]
        assert verification["complete"] is complete
        assert (verification["outcome"] == "verified_complete") is complete
        receipt = verification["shopping"]
        assert receipt["verified"] == count
        assert receipt["unit"] == unit
        assert len(set(receipt["evidence_ids"])) == count
        assert set(receipt["evidence_ids"]) <= {p["evidence_id"] for p in result["products"]}
        assert publishable(runner(turn, result), time.time())
        assert result["metrics"]["model_calls"] == 0


@pytest.mark.parametrize("question,count,complete,unit", [
    ("Find two different fountains under €50.", 1, False, "products"),
    ("Find two different products under €50.", 1, False, "products"),
    ("Find 1 fountain under €50.", 1, True, "products"),
    ("Find three distinct models up to €50.", 1, False, "products"),
    ("Find two offers below €50.", 2, True, "offers"),
    ("Find three deals below €50.", 2, False, "offers"),
    ("Show at least two retailers below €50.", 2, True, "sellers"),
    ("Find three sellers under €50.", 2, False, "sellers"),
    ("Compare three fountains up to EUR 50.", 1, False, "products"),
    ("I need two fountains under €50.", 1, False, "products"),
    ("Recommend 2 fountains under €50.", 1, False, "products"),
    ("Find a fountain under €45.50.", 0, False, "products"),
    ("Find a fountain up to €45.50.", 1, True, "products"),
    ("Find a fountain below €45.50.", 0, False, "products"),
    ("Find three or more products under €50.", 1, False, "products"),
])
async def test_one_model_from_two_retailers_does_not_prove_two_products(question, count, complete, unit):
    session = purchase(question)
    add(session, 1)
    add(session, 2)
    await assert_verdict(session, count, complete, unit=unit)


@pytest.mark.parametrize("second,distinct", [
    ({"model": "V34"}, True), ({"model": "R-28"}, False), ({"model": "R 28"}, False),
    ({"model": "V34", "price": "50"}, False),
    ({"model": "V34", "currency": "USD"}, False),
    ({"model": "V34", "stock": "SoldOut"}, False),
    ({"model": "V34", "stock": "Discontinued"}, False),
    ({"model": "V34", "stock": "OutOfStock"}, False),
    ({"model": "V34", "name": "Unrelated plate"}, False),
    ({"model": "V34", "gtin": "4006381333931"}, False),
    ({"condition": "UsedCondition"}, False),
])
async def test_qualification_is_per_observed_product(second, distinct):
    session = purchase("Show me two fountains under €50.")
    add(session, 1, gtin="4006381333931")
    add(session, 2, **second)
    await assert_verdict(session, 2 if distinct else 1, distinct)


@pytest.mark.parametrize("noun,count", [("retailers", 1), ("offers", 1), ("models", 1)])
async def test_same_seller_and_model_on_different_sites_count_once(noun, count):
    session = purchase(f"List two {noun} under €50.")
    add(session, 1, retailer="Ridge Depot")
    add(session, 2, retailer="Ridge depot")
    await assert_verdict(session, count, False, unit={"models": "products", "retailers": "sellers"}.get(noun, noun))


async def test_exact_count_is_a_selection_limit_and_preserves_evidence():
    session = purchase("Find exactly two fountains under €50.")
    for i in range(3):
        add(session, i, model=f"A{i}", price=str(45-i))
    await assert_verdict(session, 2, True)
    assert [p["price"] for p in session.products] == ["43", "44"]
    assert len([row for row in session.evidence.values() if row["kind"] == "structured"]) == 3


async def test_count_shortfall_blocks_early_exit_even_with_many_offers():
    session = purchase("Find two fountains under €50")
    for i in range(6):
        add(session, i)
    assert not session.sufficient()
    add(session, 6, model="R20")
    assert session.sufficient()


async def test_counted_offer_must_belong_to_requested_product():
    session = purchase("Find two offers for fountains under €50.")
    add(session, 1)
    add(session, 2, name="Unrelated bowl")
    await assert_verdict(session, 1, False, unit="offers")


async def test_unrelated_accurate_claims_cannot_establish_purchase_objective():
    session = purchase("Find one fountain under €50.")
    add(session, 1, claim="This store is open on weekdays and Saturday.")
    add(session, 2, claim="This company provides a large visitor car park.")
    await assert_verdict(session, 1, False)


@pytest.mark.parametrize("field,value", [
    ("model", "Uno"), ("price", "1.00"), ("currency", "USD"), ("availability", "In stock"),
    ("name", "Invented"), ("url", "https://other.example.org/bogus"), ("retailer", "Different seller"),
    ("gtin", "4006381333931"),
])
async def test_changed_projection_cannot_invent_new_evidence_at_handoff_or_restart(field, value):
    session = purchase("Find two fountains under €50.")
    add(session, 1)
    add(session, 2, stock="SoldOut")
    result = await session.run()
    bad = deepcopy(result)
    bad["products"][1][field] = value
    assert not publishable(runner(session, bad), time.time())
    session.products[1][field] = value
    # A lease-bound capture is only an input. A fresh checksum over a
    # damaged projection cannot authorize the following attempt either.
    recovered = engine(session.question.question, mode=Mode.SHOPPING, saved=freeze(session))
    assert not recovered.resumed


async def test_presentation_cannot_promote_a_partial_verdict():
    session = purchase("Find two fountains below €60.")
    add(session, 1)
    add(session, 2)
    result = await session.run()
    assert result["quality"] == "partial"
    result["quality"] = "complete"
    result["verification"].update(complete=True, outcome="verified_complete", missing=[])
    assert not publishable(runner(session, result), time.time())


@pytest.mark.parametrize("predicate,conflict", [
    ("costs €81.", True),
    ("is priced at 61 EUR.", True),
    ("does not cost €45.50.", True),
    ("costs €45.50.", False),
    ("does not cost €70.", False),
    ("was priced at €60.", False),
    ("costs €60 per month.", False),
    ("costs €100 with installation.", False),
    ("pedestal costs €65.", False),
    ("costs £60.", False),
    ("weighs 32 kg.", False),
])
async def test_current_price_must_agree_with_direct_prose_about_the_same_offer(predicate, conflict):
    session = purchase("Find two fountains under €50.")
    name = "Valley Exposition Art Nouveau fountain"
    add(session, 1, name=name, claim=f"The {name} {predicate}")
    add(session, 2, model="M71")
    await assert_verdict(session, 1 if conflict else 2, not conflict)


async def test_even_unquoted_price_disagreement_keeps_a_reference_and_blocks_promotion():
    session = purchase("Find one fountain under €50.")
    name = "Valley Exposition Art Nouveau fountain"
    add(session, 1, name=name, claim=f"The {name} costs €96.")
    identifier, = session.claims.pop()["evidence"]
    add(session, 2)
    add(session, 3)
    result = await session.run()
    verdict = result["verification"]
    assert verdict["outcome"] == "unresolved"
    assert verdict["shopping"]["price_conflicts"] == {session.products[0]["evidence_id"]: [identifier]}
    assert publishable(runner(session, result), time.time())
    verdict.update(complete=True, outcome="verified_complete", missing=[])
    result["quality"] = "complete"
    assert not publishable(runner(session, result), time.time())


async def test_another_shop_can_have_its_own_price():
    session = purchase("Find two offers for the same model under €50.")
    name = "Valley Exposition Art Nouveau fountain"
    add(session, 1, name=name, claim=f"The {name} costs €45.50.")
    add(session, 2, name=name, price="39")
    await assert_verdict(session, 2, True, unit="offers")


@pytest.mark.parametrize("change", ["answer", "claim", "reference", "duplicate_observation", "fact_requirements"])
async def test_fresh_projection_digest_cannot_substitute_unsupported_prose_or_evidence(change):
    session = purchase("Find two fountains under €50.")
    add(session, 1)
    add(session, 2, model="R51")
    result = await session.run()
    assert result["quality"] == "complete"
    if change == "answer":
        result["answer"] = "The Valley fountain costs €700."
    elif change == "claim":
        result["claims"][0]["text"] = "The Valley fountain costs €700."
        result["answer"] = report_markdown(result["claims"], session.evidence, session.sources, Mode.SHOPPING)
    elif change == "reference":
        result["claims"][0]["evidence"] = ["absent"]
    elif change == "duplicate_observation":
        result["evidence"].append(deepcopy(result["evidence"][0]))
    else:
        result["verification"]["fact_requirements"] = [{"gap": "unsupported"}]
    assert not publishable(runner(session, result), time.time())


@pytest.mark.parametrize("second,expected", [
    ({"price": "50"}, 1), ({"condition": "NewCondition"}, 1),
    ({"name": "Unrelated bowl"}, 1), ({"price": "49.99"}, 2),
])
async def test_budget_change_does_not_erase_the_original_user_scope_on_resume(second, expected):
    goal = "Find two used fountains below €60."
    history = [conversation_turn("a", goal, country=None, memory=saved(context(goal, [])))]
    question = Question(question="Change my budget to under €50.")
    intent, mode = route(question, history)
    assert (intent, mode) == ("follow_up", Mode.SHOPPING)
    scope = build_context(question, history, intent, mode)
    gate = asyncio.Event()
    gate.set()

    async def emit(*args, **kwargs):
        pass

    def prepare(snapshot=None):
        return Research("reader", question, mode, intent, budget_for(mode), time.monotonic() + 45, history,
                        emit, gate, model=object(), saved=snapshot, context=scope)

    fresh = prepare()
    fresh.search_done = fresh.synthesis_done = True
    add(fresh, 1, condition="UsedCondition")
    add(fresh, 2, model="T82", **{"condition": "UsedCondition", **second})
    restored = prepare(freeze(fresh))
    assert restored.resumed
    for item in fresh, restored:
        result = await item.run()
        receipt = result["verification"]["shopping"]
        assert (receipt["minimum"], receipt["verified"]) == (2, expected)
        assert result["verification"]["complete"] is (expected == 2)
        assert publishable(runner(item, result), time.time())
