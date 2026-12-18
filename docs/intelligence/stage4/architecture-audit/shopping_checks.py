"""In-memory offer and cited factual claims through Research.run and checkpoint resume."""
import asyncio
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_tree import revision  # noqa: E402
import conftest  # noqa: E402,F401
from app.research.contracts import Mode, Question, budget_for, route  # noqa: E402
from app.research.retrieval import Response, extract  # noqa: E402
from app.research.search import Hit  # noqa: E402
from app.research.service import Research  # noqa: E402

# One domestic laptop, in stock at NGN 950,000, and one supporting editorial page.
QUESTIONS = (
    ("within", "Find a laptop under ₦1000000 in Nigeria.", True),
    ("under_equal", "Find a laptop under ₦950000 in Nigeria.", False),
    ("below_equal", "Find a laptop below ₦950000 in Nigeria.", False),
    ("inclusive_equal", "Find a laptop up to ₦950000 in Nigeria.", True),
    ("over", "Find a laptop in Nigeria under ₦900000", False),
    ("over_period", "Find a laptop in Nigeria under ₦900000.", False),
    ("over_grouped", "Find a laptop in Nigeria under ₦900,000.", False),
    ("over_comma", "Find a laptop under ₦900000, in Nigeria.", False),
    ("count", "Find 3 laptops under ₦1 million in Nigeria.", False),
    ("count_word", "Find two different laptops under ₦1 million in Nigeria.", False),
    ("count_min", "Find at least 2 laptops under ₦1 million in Nigeria.", False),
)
TEXT = ("The Vela laptop costs ₦950000 in Nigeria.",
        "The Vela laptop ships with 512 GB of storage in Nigeria.")


def sources():
    data = {
        "@type": "Product", "name": "Vela laptop", "model": "A10",
        "additionalProperty": {"name": "Storage", "value": "512 GB"},
        "offers": {"@type": "Offer", "priceCurrency": "NGN", "price": "950000",
                   "availability": "https://schema.org/InStock",
                   "shippingDetails": {"shippingDestination": {"addressCountry": "NG"}}},
    }
    for i, domain in enumerate(("north.example.org", "west.example.net")):
        url = f"https://{domain}/vela"
        title = "Vela laptop" if i == 0 else "Storage advice"
        metadata = "" if i else f'<script type="application/ld+json">{json.dumps(data)}</script>'
        body = f"<html><title>{title}</title><body><p>{TEXT[i]}</p>{metadata}</body></html>"
        doc = extract(Response(url, body.encode(), "text/html", "utf-8", {}), True)
        hit = Hit(title, url, url, "", "synthetic", domain, None, time.time(), i, "text/html", {}, "laptop")
        yield hit, doc


async def record(label, prompt, expected, *, panel=None):
    answers, states = [], []
    if panel:
        request = Question(question=prompt, mode=Mode.SHOPPING, country=panel["market"])
        documents, quotes = panel["sources"], panel["quotes"]
    else:
        request = Question(question=prompt)
        documents, quotes = sources(), TEXT
    intent, mode = route(request, [])
    if mode != Mode.SHOPPING:
        raise AssertionError(f"Unexpected routing to {mode}")

    async def emit(*args, **kwargs):
        pass

    async def save(value):
        states.append(value)

    gate = asyncio.Event()
    gate.set()

    def session(saved=None):
        return Research("synth", request, mode, intent, budget_for(mode), time.monotonic()+25,
                        [], emit, gate, model=object(), checkpoint=save, saved=saved)

    engine = session()
    engine.search_done = True
    for hit, doc in documents:
        engine.collect_source(hit, doc)
    if not panel:
        assert len(engine.products) == 1
    refs = {row["quote"]: key for key, row in engine.evidence.items()}

    async def propose(kind, instruction, schema, data, **kwargs):
        answers.append(kind)
        if kind == "research_synthesis":
            offered = {row["id"] for row in data["evidence"]}
            proposals = [{"kind": "fact", "text": text, "evidence": [refs[text]]}
                         for text in quotes if refs[text] in offered]
            return schema(claims=proposals)
        if kind == "research_verify":
            return schema(checks=[{"claim": i, "status": "supported", "evidence": row["evidence"]}
                                  for i, row in enumerate(data["candidates"])])
        raise AssertionError(kind)

    engine.ask = propose
    result = await engine.run()
    recovered = session(states[-1])
    assert recovered.resumed and recovered.search_done and recovered.synthesis_done
    replay = await recovered.run()
    trace = {
        "id": label, "objective": prompt, "expected_complete": expected,
        "quality": result["quality"], "replay_quality": replay["quality"],
        "products": [{key: product.get(key) for key in ("name", "price", "budget_requested", "within_budget")}
                     for product in result["products"]],
        "claims": [c["text"] for c in result["claims"]], "simulated_calls": answers,
        "has_verification": "verification" in result, "notes": result["notes"],
    }
    if panel:
        trace.update(
            product_identities=[[p["name"], p["model"], p["retailer"]] for p in result["products"]],
            restored_offers=[[p["name"], p["price"], p["retailer"]] for p in replay["products"]],
            retrieved=len(documents), intended_offers=panel["offers"],
            verification=result.get("verification"), restored_verification=replay.get("verification"),
            quoted_sources=len(set(refs).intersection(quotes)),
        )
    return trace


if __name__ == "__main__":
    rows = [asyncio.run(record(*trial)) for trial in QUESTIONS]
    print(json.dumps({
        "revision": revision,
        "rows": rows,
    }, indent=2))
