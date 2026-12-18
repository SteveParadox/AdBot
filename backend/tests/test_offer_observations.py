"""Adverse observations from seller pages must survive to publication and stay out of durable facts."""
from copy import deepcopy
import json
import time

import pytest

from app.research.publication import publishable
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
    ("is currently out of stock.", "availability"),
    ("is not available to order.", "availability"),
    ("is refurbished.", "condition"),
    ("costs $51.", "price"),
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
