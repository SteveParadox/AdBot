"""Independent shopping transfer panel with fixed seller, offer and product relationships."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shopping_checks import Hit, Response, extract, record, revision  # noqa: E402

PIN = "ff98918258e71fad03f87186f2f57b0dfd2350a139adcd9bb7eed49837114b57"
MARKETS = {"a": "west.example.net", "b": "east.example.com", "c": "south.example.org"}


def document(domain, path, text, rank, data=None):
    url = f"https://{domain}/{path}"
    title = "UK phone offers"
    metadata = f'<script type="application/ld+json">{json.dumps(data)}</script>' if data else ""
    body = f"<html><title>{title}</title><body><p>{text}</p>{metadata}</body></html>"
    page = extract(Response(url, body.encode(), "text/html", "utf-8", {}), True)
    hit = Hit(title, url, url, "", "synthetic", domain, None, page.retrieved, rank, "text/html", {}, "phone")
    return hit, page


def prepare(data, offers):
    facts, pages = [], []
    identifiers = offers.split()
    for rank, choice in enumerate(identifiers):
        vendor, identity, price = choice[0], choice[1], choice[2:]
        seller = data["sellers"][vendor]
        name, brand, model, mpn = data["products"][identity]
        source = {
            "@type": "Product", "name": name, "brand": brand, "model": model, "mpn": mpn,
            "itemCondition": "https://schema.org/NewCondition",
            "additionalProperty": {"name": "Storage", "value": "128 GB"},
            "offers": {"@type": "Offer", "priceCurrency": data["currency"], "price": price,
                       "seller": {"@type": "Organization", "name": seller},
                       "availability": "https://schema.org/InStock",
                       "shippingDetails": {"shippingDestination": {"addressCountry": data["market"]}}},
        }
        text = f"The {name} costs £{price} at {seller} in the UK."
        facts.append(text)
        pages.append(document(MARKETS[vendor], identity, text, rank, source))
    # A separate article covers one technical fact. It never supplies an additional sale.
    first = data["products"][identifiers[0][1]][0]
    article = f"The {first} has 128 GB of internal storage."
    pages.append(document("north.example.edu", "article", article, len(pages)))
    facts.append(article)
    return {"market": data["market"], "offers": len(identifiers), "sources": pages, "quotes": facts}


async def evaluate():
    raw = (HERE / "paired-shopping.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("Different input panel")
    data = json.loads(raw)
    assert len(data["objectives"]) == len({case[1] for case in data["objectives"]}) == 20
    output = []
    for ordinal, (group, objective, sufficient, insufficient) in enumerate(data["objectives"], 1):
        for offers, complete in ((sufficient, True), (insufficient, False)):
            started = time.perf_counter()
            row = await record(ordinal, objective, complete, panel=prepare(data, offers))
            # The host decides sufficiency from the pre-labelled inputs.
            output.append({**row, "offered": offers, "group": group,
                           "first_accepted": row["quality"] == "complete",
                           "restored_accepted": row["replay_quality"] == "complete",
                           "wall_ms": round((time.perf_counter() - started) * 1000, 2)})
    print(json.dumps({"revision": revision, "panel": PIN, "rows": output}, indent=2))


if __name__ == "__main__":
    asyncio.run(evaluate())
