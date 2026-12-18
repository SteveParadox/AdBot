"""Adverse observations from seller pages must survive to publication and stay out of durable facts."""
from copy import deepcopy
import json
import time

import pytest

from app.research.publication import publishable
from app.research.evidence import citation_markdown
from app.research.retrieval import Response, extract
from app.research.search import Hit
from test_shopping_verification import add as add_product, assert_verdict, purchase, runner


TITLE = "Stonebridge North Park garden fountain"
TASK = "Find two new in-stock garden fountains under $50 each in the United States."


def add(session, index, **fields):
    add_product(session, index, destination="US", **fields)


@pytest.mark.parametrize("statement,conflict", [
    ("is used.", "condition"),
    ("is no longer in stock.", "availability"),
    ("is sold out.", "availability"),
    ("can only be pre-ordered.", "availability"),
    ("is only available for preorders.", "availability"),
    ("is on back order.", "availability"),
    ("is no longer available for immediate delivery.", "availability"),
    ("is in stock, but no longer available.", "availability"),
    ("is currently out of stock.", "availability"),
    ("is not available to order.", "availability"),
    ("is refurbished.", "condition"),
    ("costs $51.", "price"),
    ("costs $51 before the optional insurance fee.", "price"),
    ("is priced at $51 excluding optional installation.", "price"),
    ("costs $51 before taxes and shipping.", "price"),
    ("costs $51 plus delivery.", "price"),
    ("costs $51 before any express shipping fees.", "price"),
    ("costs $51 excluding the local sales tax.", "price"),
    ("is priced at $51 each, exclusive of shipping and handling.", "price"),
    ("costs $51 prior to any local surcharges.", "price"),
    ("is unavailable rather than in stock.", "availability"),
    ("costs $51 per unit.", "price"),
    ("costs $51 each.", "price"),
    ("is priced at $46.", "price"),
    ("does not cost $45.50.", "price"),
    ("costs $45.50 per month to rent.", "price"),
    ("is available only for a $45.50 deposit.", "price"),
    ("was priced at $99.", None),
    ("is new.", None),
    ("is in stock.", None),
    ("is not used.", None),
    ("is used by professional contractors.", None),
    ("costs CAD 75.", None),
    ("costs CAD 75 excluding optional installation.", None),
    ("costs $45.50 before optional installation.", None),
    ("costs $51 with optional installation.", None),
    ("costs $51 including taxes and delivery.", None),
    ("costs $51 with a delivery fee.", None),
    ("costs $51 after sales tax.", None),
    ("costs $45.50 before any delivery charge.", None),
    ("is in stock instead of unavailable.", None),
    ("costs $51 before the spring sale.", None),
    ("was priced at $51 excluding optional installation.", None),
    ("costs $45.50.", None),
    ("replacement cover is sold out.", None),
])
async def test_same_offer_direct_current_prose_is_an_independent_veto(statement, conflict):
    session = purchase(TASK)
    assert session.country == "US"
    claim = f"The {TITLE} {statement}"
    add(session, 1, name=TITLE, currency="USD", claim=claim)
    add(session, 2, name="Avon garden fountain", currency="USD", model="RT73")
    await assert_verdict(session, 1 if conflict else 2, not conflict)
    if conflict:
        assert any(row["reason"] == "offer_" + conflict for row in session.evidence_graph["conflicts"])
        assert next(row["kind"] for row in session.claims if row["text"] == claim) == "excerpt"
        row = next(row for row in session.evidence.values() if row["quote"] == claim)
        assert row["offer_observation"]["volatile_fields"]


@pytest.mark.parametrize("predicate,conflict", [
    ("is factory new.", True),
    ("is brand-new.", True),
    ("is used, not refurbished.", True),
    ("is used as opposed to refurbished.", True),
    ("is pre-owned rather than refurbished.", True),
    ("is factory new instead of refurbished.", True),
    ("is pre-owned and comes in a new box.", True),
    ("is not refurbished, but comes sealed.", True),
    ("is factory refurbished.", False),
    ("is refurbished, not new.", False),
    ("is refurbished rather than used.", False),
    ("is refurbished instead of new.", False),
    ("is refurbished as opposed to brand new.", False),
    ("is refurbished and includes new batteries.", False),
    ("is refurbished, but its case is factory new.", False),
    ("is refurbished; a new battery is included.", False),
    ("is used by professional contractors.", False),
])
async def test_condition_clauses_do_not_borrow_an_accessory_or_purpose(predicate, conflict):
    session = purchase("Find two refurbished garden fountains under $50 in the United States.")
    claim = f"The {TITLE} {predicate}"
    add(session, 1, name=TITLE, currency="USD", condition="RefurbishedCondition", claim=claim)
    add(session, 2, name="Avon garden fountain", currency="USD", condition="RefurbishedCondition", model="RT73")
    await assert_verdict(session, 1 if conflict else 2, not conflict)
    if conflict:
        assert any(row["reason"] == "offer_condition" for row in session.evidence_graph["conflicts"])
        row = next(row for row in session.evidence.values() if row["quote"] == claim)
        assert row["offer_observation"]["volatile_fields"]


def catalog(session, prose, index=1):
    host = f"garden{index}.org"
    url = f"https://{host}/details"
    product = {"@type": "Product", "name": TITLE, "model": "M24", "brand": "Stonebridge",
               "offers": {"@type": "Offer", "price": "45.50", "priceCurrency": "USD",
                          "shippingDetails": {"shippingDestination": {"addressCountry": "US"}},
                          "availability": "InStock", "itemCondition": "NewCondition"}}
    intro = f"The {TITLE} comes in three finishes for outdoor use."
    html = f'<title>{TITLE}</title><p>{intro}</p><p>{prose}</p><script type="application/ld+json">{json.dumps(product)}</script>'
    doc = extract(Response(url, html.encode(), "text/html", "utf-8", {}), True)
    hit = Hit(TITLE, url, url, "", "synthetic", host, None, time.time(), index, "text/html", {}, "garden fountain")
    session.collect_source(hit, doc)
    identifiers = {r["quote"]: k for k, r in session.evidence.items() if r["source_url"] == url}
    session.claims.append({"text": intro, "kind": "fact", "evidence": [identifiers[intro]]})
    return identifiers


@pytest.mark.parametrize("following,disputed", [
    ("Its purchase price is $75.", True),
    ("Its purchase price is $45.50.", False),
    ("The cover costs $72.", False),
    ("It is unavailable.", True),
    ("The pump is sold out.", False),
])
async def test_short_adjacent_statement_keeps_original_quote_and_actor(following, disputed):
    session = purchase(TASK)
    refs = catalog(session, f"The {TITLE} costs $45.50. {following}")
    assert following in refs
    add(session, 2, name="Avon garden fountain", currency="USD", model="RT73")
    await assert_verdict(session, 1 if disputed else 2, not disputed)


def instrument(session, paragraphs, *, title="Riverside Pearl anemometer"):
    url = "https://weather.example.org/details"
    product = {"@type": "Product", "name": title, "model": "E58", "brand": "Riverside", "category": "Anemometers",
               "offers": {"@type": "Offer", "price": "25.00", "priceCurrency": "EUR", "availability": "InStock"}}
    intro = f"The {title} appears in the anemometers catalog."
    text = "".join(f"<p>{line}</p>" for line in [intro, *paragraphs])
    html = f'<title>{title}</title><main>{text}</main><script type="application/ld+json">{json.dumps(product)}</script>'
    doc = extract(Response(url, html.encode(), "text/html", "utf-8", {}), True)
    hit = Hit(title, url, url, "", "synthetic", "weather.example.org", None, time.time(), 1, "text/html", {}, "anemometers")
    session.collect_source(hit, doc)
    ids = {r["quote"]: k for k, r in session.evidence.items() if r["source_url"] == url and r["kind"] == "quote"}
    if intro in ids:
        session.claims.append({"text": intro, "kind": "fact", "evidence": [ids[intro]]})
    return ids


@pytest.mark.parametrize("extra,count", [
    ("costs €36 before applicable shipping charges.", 1),
    ("costs €25 before local taxes.", 2),
    ("costs €25. Its purchase price is €37.", 1),
    ("costs €25. The mount costs €37 separately.", 2),
    ("is sold out.", 1),
])
async def test_observed_item_identity_retains_commercial_terms_without_query_overlap(extra, count):
    session = purchase("Find two anemometers under €30 each.")
    statement = f"The Riverside Pearl anemometer {extra}"
    filler = [f"The anemometers brochure lists different revisions for customer region {i}." for i in range(11)]
    ids = instrument(session, [*filler, statement])
    assert all(sentence + "." in ids for sentence in statement.rstrip(".").split(". "))
    add(session, 2, name="Island Breeze anemometer", price="24")
    await assert_verdict(session, count, count == 2)


async def test_commercial_overflow_does_not_let_markup_override_unretained_terms():
    session = purchase("Find two anemometers under €30 each.")
    ids = instrument(session, [f"The Riverside Pearl anemometer costs €{i + 25}." for i in range(15)])
    assert len(ids) <= 12
    add(session, 2, name="Island Breeze anemometer", price="24")
    await assert_verdict(session, 1, False)


async def test_short_current_product_statement_is_not_lost_to_article_line_length():
    session = purchase("Find two anemometers under €30 each.")
    assert "The Peak is sold out." in instrument(session, ["The Peak is sold out."], title="Peak")
    add(session, 2, name="Island Breeze anemometer", price="24")
    await assert_verdict(session, 1, False)


@pytest.mark.parametrize("title", ["Market Grove clock", "Gale fountain cover", "Gale filter for garden fountains"])
@pytest.mark.parametrize("enough", [False, True])
async def test_unrelated_catalog_rows_stay_out_of_factual_support_and_memory(title, enough):
    session = purchase("Find two garden fountains under €60.")
    add_product(session, 1, name=TITLE)
    bad = f"The {title} appears in the retailer's main inventory."
    add_product(session, 2, name=title, claim=bad, model="Q35")
    if enough:
        add_product(session, 3, name="Avon garden fountain", model="RT73")
    await assert_verdict(session, 2 if enough else 1, enough)
    assert any(row["quote"] == bad for row in session.evidence.values())
    assert all(title not in row["text"] for row in session.claims if row["kind"] == "fact")
    assert any(TITLE in row["text"] for row in session.claims if row["kind"] == "fact")
    if not enough:
        assert "independent_factual_sources" in session.evidence_graph["objective_checks"]["missing"]


async def test_relevant_alternative_can_supply_context_even_when_over_budget():
    session = purchase("Find two garden fountains under €60.")
    add_product(session, 1, name=TITLE)
    add_product(session, 2, name="Avon garden fountain", model="RT73", price="85")
    await assert_verdict(session, 1, False)
    assert any("Avon garden fountain" in row["text"] for row in session.claims if row["kind"] == "fact")


@pytest.mark.parametrize("quantity", ["two", "exactly two", "at most two"])
async def test_recomputed_publication_rejects_unrelated_fact_on_an_otherwise_complete_result(quantity):
    session = purchase(f"Find {quantity} garden fountains under €60.")
    add_product(session, 1, name=TITLE)
    add_product(session, 2, name="Avon garden fountain", model="RT73")
    add_product(session, 3, name="Opal umbrella", model="G61")
    unrelated = deepcopy(session.claims[-1])
    result = await session.run()
    assert result["quality"] == "complete"
    assert len(result["products"]) == (3 if quantity == "two" else 2)
    assert publishable(runner(session, result), time.time())
    result["claims"].append(unrelated)
    result["answer"] = citation_markdown(result["claims"], session.evidence, session.sources, require_all=True)
    assert not publishable(runner(session, result), time.time())


async def test_volatile_prose_is_not_a_durable_fact_even_when_it_agrees_with_the_price():
    session = purchase(TASK)
    claim = f"The {TITLE} costs $45.50."
    add(session, 1, name=TITLE, currency="USD", claim=claim)
    add(session, 2, name="Avon garden fountain", currency="USD", model="RT73")
    result = await session.run()
    assert result["verification"]["complete"]
    row = next(r for r in result["evidence"] if r["quote"] == claim)
    assert row["offer_observation"]["volatile_fields"]
    bad = deepcopy(result)
    next(r for r in bad["evidence"] if r["quote"] == claim).pop("offer_observation")
    assert not publishable(runner(session, bad), time.time())


@pytest.mark.parametrize("propose,expected", [(True, "complete"), (False, "partial")])
async def test_bounded_batches_preserve_access_to_the_complementary_text(propose, expected):
    session = purchase(TASK)
    add(session, 1, name=TITLE, currency="USD")
    add(session, 2, name="Avon garden fountain", currency="USD", model="RT73")
    session.synthesis_done = False
    session.claims.clear()
    batches = []

    async def propose_quotes(kind, prompt, schema, payload):
        if kind == "research_synthesis":
            rows = payload["evidence"]
            batches.append({r["kind"] for r in rows})
            return schema(claims=[{"kind": "fact", "text": r["quote"], "evidence": [r["id"]]}
                                  for r in rows if r["kind"] == "quote" and propose])
        assert kind == "research_verify"
        return schema(checks=[{"claim": i, "status": "supported", "evidence": r["evidence"]}
                              for i, r in enumerate(payload["candidates"])])

    session.ask = propose_quotes
    result = await session.run()
    assert batches == [{"quote", "structured"}] * 2
    assert result["quality"] == expected
    assert publishable(runner(session, result), time.time())
