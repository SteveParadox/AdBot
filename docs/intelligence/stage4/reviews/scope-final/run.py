"""Run the local worker and publication fence over synthetic provider responses."""

import argparse
import asyncio
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, process_time

import httpx
import pytest
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES  # noqa: E402

URLS = ("https://cedar.example.org/catalog/north", "https://linden.example.net/inventory/south")
SEARCH = "search.example.org"
PROVIDER = "model.example.org"
API = "/api/research/v1"


def page(index, item):
    shipping = {"shippingDestination": {"addressCountry": item.ships}}
    if item.shipping_fee:
        shipping["shippingRate"] = {"value": item.shipping_fee, "currency": item.currency}
        shipping["description"] = "Shipping charge $" + item.shipping_fee
    offer = {"@type": "Offer", "price": item.amount, "priceCurrency": item.currency,
             "seller": {"@type": "Organization", "name": item.seller}, "url": URLS[index],
             "itemCondition": "https://schema.org/" + item.condition, "shippingDetails": shipping}
    if item.stock:
        offer["availability"] = "https://schema.org/" + item.stock
    if item.expires:
        offer["priceValidUntil"] = item.expires
    data = {"@context": "https://schema.org", "@type": "Product", "brand": item.brand,
            "model": item.model, "name": item.name, "category": item.category, "sku": item.sku,
            "offers": offer, "additionalProperty": [{"name": k, "value": v} for k, v in item.specs]}
    if item.domestic_condition:
        data["itemCondition"] = "https://schema.org/" + item.domestic_condition
    intro = (f"{item.seller} lists the {item.name} in its online catalog of {item.category.lower()}."
             if not index else
             f"The {item.name} appears on the {item.category.lower()} page maintained by {item.seller}.")
    return ("<!doctype html><html><head><title>" + escape(item.name) + "</title>"
            '<script type="application/ld+json">' + json.dumps(data) + "</script></head><body>"
            "<main><h1>" + escape(item.name) + "</h1><p>" + escape(intro) + "</p><p>" +
            escape(item.prose) + "</p></main></body></html>")


def model_reply(payload):
    purpose = payload["purpose"]
    if purpose == "research_plan":
        return {"queries": [], "gaps": []}
    if purpose == "research_synthesis":
        return {"claims": [
            {"text": row["quote"], "kind": "fact", "evidence": [row["id"]]}
            for row in payload["evidence"] if row["kind"] == "quote"
        ][:5]}
    if purpose == "research_verify":
        return {"checks": [
            {"claim": i, "status": "supported", "evidence": row["evidence"]}
            for i, row in enumerate(payload["candidates"])
        ]}
    raise ValueError("Unrecognized model request")


def transport(listings, counts):
    async def respond(request):
        host = request.url.host
        if host == PROVIDER:
            payload = json.loads(json.loads(request.content)["messages"][1]["content"])
            answer = model_reply(payload)
            counts["calls"].append(payload["purpose"])
            counts["input_bytes"] += len(request.content)
            encoded = json.dumps(answer)
            counts["output_bytes"] += len(encoded.encode())
            return httpx.Response(200, json={"message": {"content": encoded}, "done": True,
                                             "prompt_eval_count": 160, "eval_count": 96})
        if host == SEARCH:
            counts["searches"] += 1
            return httpx.Response(200, json={"results": [
                {"url": URLS[i], "title": listing.name, "content": listing.category}
                for i, listing in enumerate(listings)
            ]})
        if request.url.path == "/robots.txt" and host in ("cedar.example.org", "linden.example.net"):
            return httpx.Response(404)
        if str(request.url) in URLS and request.method == "GET":
            index = URLS.index(str(request.url))
            counts["documents"].append(index)
            return httpx.Response(200, text=page(index, listings[index]), headers={"Content-Type": "text/html"})
        counts["unexpected"] += 1
        raise AssertionError("Unplanned fixture traffic")
    return httpx.MockTransport(respond)


@asynccontextmanager
async def simulated_proxy(*_a, **_kw):
    yield None


def configure(patch):
    from app.config import settings
    from app.research.retrieval import DOCUMENTS, ROBOTS
    from app.research.search import HEALTH, QUERIES, ProviderHealth

    cfg = settings()
    for k, v in {
        "memory_enabled": True, "research_enabled": True, "research_browser_enabled": False,
        "research_semantic_ranking_enabled": False, "research_provider_order": "searxng",
        "research_searxng_url": "http://" + SEARCH, "research_provider_rpm": 600,
        "ai_provider": "local", "ai_model": "scripted-review",
        "ai_base_url": "http://" + PROVIDER + "/v1", "ai_ollama_native": True, "ai_retries": 0,
    }.items():
        patch.setattr(cfg, k, v)
    for cache in (QUERIES, DOCUMENTS, ROBOTS):
        cache.items.clear()
    for name in HEALTH:
        patch.setitem(HEALTH, name, ProviderHealth())
    patch.setattr("app.research.search.egress_proxy", simulated_proxy)
    patch.setattr("app.research.retrieval.egress_proxy", simulated_proxy)


def project(task, case, counts):
    from app.db import MemoryEntry, ResearchTask, transaction

    result = task.get("result") or {}
    verdict = result.get("verification") or {}
    receipt = verdict.get("shopping") or {}
    with transaction() as session:
        saved = session.get(ResearchTask, task["id"])
        assert saved.result == result
        entries = session.scalars(select(MemoryEntry).where(
            MemoryEntry.source_job_id == task["id"])).all()
        retained = sorted(entry.content for entry in entries if entry.category == "semantic")
        episodic = sum(entry.category == "episodic" for entry in entries)
        charges = {k: v for k, v in saved.usage.items() if isinstance(v, int)}
    sources = {row["id"]: URLS.index(row["url"]) for row in result.get("sources", [])}
    evidence = {row["id"]: row for row in result.get("evidence", [])}
    products = []
    for item in result.get("products", []):
        ref = item["evidence_id"]
        source = sources[item["source_id"]]
        witness = evidence[ref]
        record = json.loads(witness["quote"])
        offer = record["offer"]
        given = case.listings[source]
        fields_match = (item["source_id"] == witness["source_id"] and item["url"] == URLS[source]
                        and item["name"] == record["product"] == given.name
                        and item["model"] == record["model"] == given.model
                        and item["retailer"] == offer["seller"] == given.seller
                        and item["price"] is not None and item["price"] == offer.get("price")
                        and item["currency"] == offer.get("priceCurrency") == given.currency)
        anchored = fields_match and Decimal(item["price"]) == Decimal(given.amount)
        products.append({"source": source, "cited": ref in receipt.get("evidence_ids", []),
                         "bound_text": fields_match and item["price"] == given.amount,
                         "input_amount": given.amount, "evidence_amount": offer.get("price"),
                         "bound": anchored, "amount": item["price"], "unit": item["currency"],
                         "condition": item["variant"].get("condition"), "stock": item["availability"],
                         "budget": item["within_budget"], "fit": item["suitability"]["status"]})
    return {
        "status": task["status"], "intent": task["intent"], "mode": task["mode"],
        "quality": result.get("quality"), "complete": verdict.get("complete"), "outcome": verdict.get("outcome"),
        "missing": verdict.get("missing"), "credited": receipt.get("verified"), "units": receipt.get("unit"),
        "minimum": receipt.get("minimum"), "products": sorted(products, key=lambda row: row["source"]),
        "price_disputes": len(receipt.get("price_conflicts", {})),
        "claims": [[c["kind"], c["text"], [sources[evidence[i]["source_id"]] for i in c["evidence"]]]
                   for c in result.get("claims", [])],
        "observed": [[sources[r["source_id"]], r["quote"]] for r in evidence.values() if r["kind"] == "quote"],
        "sources": sorted(sources.values()), "semantic": retained, "episodes": episodic,
        "usage": charges, **counts,
    }


async def submit(client, case, question, conversation=None):
    from app.jobs import claim
    from app.worker import execute

    counts = {"calls": [], "input_bytes": 0, "output_bytes": 0, "documents": [], "searches": 0, "unexpected": 0}
    original = httpx.AsyncClient
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(httpx, "AsyncClient",
                      lambda **kw: original(transport=transport(case.listings, counts), **kw))
        payload = {"question": question, "mode": "shopping", "country": "US"}
        if conversation:
            payload["conversation_id"] = conversation
        wall = monotonic()
        cpu = process_time()
        response = client.post(API + "/query", json=payload)
        assert response.status_code == 202, response.status_code
        task = response.json()
        assignment = claim()
        assert assignment and assignment[0] == task["id"]
        await execute(*assignment)
        result = client.get(API + "/tasks/" + task["id"])
        assert result.status_code == 200
        counts["elapsed_ms"] = round((monotonic() - wall) * 1000, 3)
        counts["cpu_ms"] = round((process_time() - cpu) * 1000, 3)
        exported = result.json()
        if exported.get("result"):
            for field in ("evidence", "search_results"):
                resource = API + "/tasks/" + task["id"] + "/" + field.replace("_", "-")
                details = client.get(resource).json()
                assert len(details["items"]) == details["total"]
                exported["result"][field] = details["items"]
        return project(exported, case, counts), task["conversation_id"]


async def run_case(case):
    from conftest import client, database

    with (pytest.MonkeyPatch.context() as patch, contextmanager(database.__wrapped__)(),
          contextmanager(client.__wrapped__)() as app):
        configure(patch)
        initial, conversation = None, None
        if case.initial:
            initial, conversation = await submit(app, case, case.initial)
        record, _ = await submit(app, case, case.question, conversation)
        return {**record, **({"initial": initial} if initial else {})}


def main(args):
    root = args.checkout.resolve()
    sys.path[:0] = [str(root / "backend"), str(root / "backend/tests")]
    sha = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    assert not os.getenv("ADBOT_TEST_DATABASE_URL") and not os.getenv("ADBOT_TEST_REDIS_URL")
    logging.disable(logging.CRITICAL)
    from conftest import engine
    assert engine.dialect.name == "sqlite"
    original = socket.socket.connect

    def local_only(sock, target):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError("Real network disabled")
        return original(sock, target)

    socket.socket.connect = local_only
    with args.destination.open("x") as output:
        for case in CASES:
            if args.only and case.code not in args.only:
                continue
            recorded = datetime.now(timezone.utc).isoformat(timespec="seconds")
            record = asyncio.run(run_case(case))
            output.write(json.dumps({"code": case.code, "revision": sha, "started": recorded, **record},
                                    ensure_ascii=False, separators=(",", ":")) + "\n")
            output.flush()
            print(case.code, record["status"], record["outcome"], record["credited"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    main(parser.parse_args())
