"""Generate owner-scoped, synthetic shopping API responses without a server or provider."""

import asyncio
from contextlib import chdir
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time

REVISIONS = {
    "control": "8a16d4267222ad6ce6565302556acd045cf863aa",
    "current": "83d5aba569e7e406b62c943bee197e00e7570f70",
    "basis": "e547b6aefffbe287afe3dd887a5760416913f36d",
    "price": "89dd73f62a86f7abc2b57f9a792ddc3734bfbfcd",
    "legacy": "ac0ff7d103a2ae221943b474de895ac1f92a3f36",
}


def fixtures(source):
    if source == "legacy":
        yield "pre_receipt", "Find two fountains under €60.", [{}, {"model": "B22"}]
        return
    name = "Lancaster classic slate fountain"
    if source in {"price", "current", "basis"}:
        yield f"{source}_price", "Find two fountains below €50.", [
            {"name": name, "claim": f"The {name} costs €63 per unit." if source == "current" else f"The {name} costs €63."},
            {"model": "PL9"},
        ]
    if source == "price":
        return
    yield f"{source}_interval", "Find two fountains above €30.01 and under €45 each.", [
        {"price": "30.01"}, {"model": "R81", "price": "30.010001"}, {"model": "R93", "price": "44.999999"},
    ]
    yield f"{source}_priced", "Find two fountains priced above €30.01 and under €45 each.", [
        {"price": "30.01"}, {"model": "R81", "price": "30.010001"}, {"model": "R93", "price": "44.999999"},
    ]
    if source in {"basis", "control"}:
        return
    for noun in ("fountains", "offers", "sellers"):
        yield noun, f"Find two {noun} under €50.", [{"retailer": "West"}, {"retailer": "East"}]
    yield "assignment", "Find two fountains from different sellers with a total budget of €50.", [
        {"retailer": r, "price": p, "model": m} for r, p, m in [
            ("Aspen", "11", "A21"), ("Vale", "46", "A21"), ("Aspen", "22", "B77"), ("Vale", "33", "B77")]]
    yield "stock", "Find two in-stock fountains under €50.", [{"stock": "SoldOut"}, {"model": "M91"}]
    yield "maximum", "Find exactly two fountains below €50.", [
        {"model": m, "price": str(p)} for p, m in [(36, "A98"), (38, "B77"), (42, "K42")]]
    yield "bad_input_price", "Find two fountains under €50.", [{"price": "7e1"}, {"model": "M91"}]
    yield "unavailable", "Find two fountains below €50.", [{"stock": "SoldOut"}, {"model": "M91", "stock": "OutOfStock"}]
    yield "availability", "Find two in-stock fountains below €50.", [
        {"name": name, "claim": f"The {name} is sold out."}, {"model": "K8"}]
    yield "condition", "Find two new fountains below €50.", [
        {"name": name, "claim": f"The {name} is refurbished."}, {"model": "K8"}]
    yield "uncited", "Find two fountains below €50.", [
        {"name": name, "claim": f"The {name} costs €63.", "uncited": True}, {"model": "K8"}]
    english = {"currency": "GBP", "destination": "GB"}
    first = {**english, "price": "28.17", "shipping_rate": {"value": "1.01", "currency": "GBP"}}
    second = {**english, "model": "BK26", "price": "39.17"}
    for label, fee in [("delivery", "1.64"), ("boundary", "1.65"), ("unknown_fee", None)]:
        yield label, "Find two fountains in the UK under £70 combined including delivery.", [
            first, {**second, "shipping_rate": {"value": fee, "currency": "GBP"} if fee else None}]
    yield "restricted_free", "Find two fountains in the UK under £45 each with free shipping.", [
        {**english, "price": "39", "shipping_rate": {"value": "0", "currency": "GBP"}},
        {**second, "shipping_constraints": {"name": "Free shipping", "eligibleTransactionVolume": {"minValue": 100}}}]
    yield "ineligible_destination", "Find two fountains in the UK under £45 each including shipping.", [
        first, {**second, "shipping_constraints": {"doesNotShip": True}}]
    yield "length", "Find two fountains under €50.", [
        {"name": "I" * 140 + " fountain", "model": "A" * 48, "retailer": "V" * 120}, {"model": "J9"}]


async def responses(source):
    from fastapi import HTTPException

    from app.db import Base, Job, ResearchConversation, ResearchTask, engine, transaction
    from app.research.api import evidence, get_conversation, sources, task
    from app.research.publication import publishable
    from test_shopping_verification import add, purchase, runner

    assert engine.url.database == ":memory:"
    Base.metadata.create_all(engine)
    collected = {}
    for label, question, rows in fixtures(source):
        session = purchase(question)
        for i, item in enumerate(rows, 1):
            skip = item.pop("uncited", False)
            add(session, i, **item)
            if skip:
                session.claims.pop()
        result = await session.run()
        assert result["metrics"]["model_calls"] == result["metrics"]["search_requests"] == 0
        assert publishable(runner(session, result), time.time()), label
        if source == "control":
            receipt = result["verification"]["shopping"]
            assert receipt["verified"] == 2 and result["quality"] == "complete"
            assert {p["model"] for p in result["products"] if p["evidence_id"] in receipt["evidence_ids"]} == {"R81", "R93"}
        with transaction() as db:
            db.add(ResearchConversation(id=label, title=label, owner="one"))
            db.add(Job(id=label, owner="one", job_type="research", status="completed", snapshot={}))
            db.flush()
            db.add(ResearchTask(job_id=label, conversation_id=label, intent="general", mode="shopping",
                                question={"question": question, "mode": "shopping"}, budget={}, result=result))
        for endpoint in (get_conversation, task, sources, evidence):
            try:
                endpoint(label, "two")
            except HTTPException as exc:
                assert exc.status_code == 404
            else:
                raise AssertionError("unexpected owner crossover")
        conversation = get_conversation(label, "one")
        returned = conversation["messages"][0]
        assert returned == task(label, "one")
        assert "evidence" not in returned["result"]
        quotes = evidence(label, "one", limit=200)
        assert quotes["total"] == len(quotes["items"]) and result["evidence"] == quotes["items"]
        assert sources(label, "one")["items"] == result["sources"]
        collected[label] = {"conversation": conversation, "quotes": quotes}
    return collected


def generate(source):
    revision = REVISIONS[source]
    paths = ["backend/app", "backend/tests/test_research_objective.py", "backend/tests/test_research_memory.py"]
    if source != "legacy":
        paths.append("backend/tests/test_shopping_verification.py")
    archive = subprocess.check_output(["git", "archive", revision, *paths])
    with tempfile.TemporaryDirectory() as temp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
            tree.extractall(temp, filter="data")
        root = Path(temp, "backend")
        if source == "legacy":
            # The helper in the later public test feeds synthetic HTML to the legacy engine.
            helper = "backend/tests/test_shopping_verification.py"
            Path(temp, helper).write_bytes(subprocess.check_output(["git", "show", REVISIONS["price"] + ":" + helper]))
        for key in list(os.environ):
            if key.startswith("ADBOT_"):
                del os.environ[key]
        os.environ.update(ADBOT_DATABASE_URL="sqlite:///:memory:", ADBOT_API_KEYS=secrets.token_hex(32),
                          ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled")
        sys.path[:0] = [str(root), str(root / "tests")]
        with chdir(root):
            return asyncio.run(responses(source))


if __name__ == "__main__":
    source, destination = sys.argv[1:]
    destination = Path(destination).resolve()
    generated = generate(source)
    destination.write_text(json.dumps(generated))
    for key, row in generated.items():
        result = row["conversation"]["messages"][0]["result"]
        verification = result.get("verification", {})
        shopping = verification.get("shopping", {})
        print(key, result["quality"], verification.get("outcome"), shopping.get("verified"),
              shopping.get("unit"), shopping.get("selected_total"), tuple(shopping.get("offer_conflicts", {}).values()))
