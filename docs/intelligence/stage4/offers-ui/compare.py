"""Replay a synthetic shopping service through the dashboard using only loopback routing.

Run on a checkout with backend test dependencies and a local dashboard server.
This is a developer-visible integration diagnostic, not an independent benchmark.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


def fixtures():
    root = Path.cwd() / "backend"
    sys.path[:0] = [str(root), str(root / "tests")]
    for key in list(os.environ):
        if key.startswith("ADBOT_"):
            del os.environ[key]
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_DATABASE_URL="sqlite:///:memory:",
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled")

    from test_shopping_verification import add, purchase
    from test_offer_observations import TASK, TITLE, add as add_us

    for issue, statement in (("availability", "is sold out."), ("condition", "is refurbished."),
                             ("price", "costs $51.")):
        session = purchase(TASK)
        add_us(session, 1, name=TITLE, currency="USD", claim=f"The {TITLE} {statement}")
        add_us(session, 2, name="Avon garden fountain", currency="USD", model="RT73")
        yield issue, session

    for label, constraint, amounts in (
        ("interval", "priced above €20 but below €40 each", ("20.01", "39.99")),
        ("shortfall", "with a combined cost under €70", ("20.01", "49.99")),
    ):
        session = purchase(f"Find two fountains {constraint}.")
        add(session, 1, price=amounts[0])
        add(session, 2, model="M51", price=amounts[1])
        yield label, session

    for label, second in (("delivery", {"value": "3", "currency": "GBP"}), ("unknown", None)):
        session = purchase("Find two fountains in the UK for under £75 in total including delivery.")
        add(session, 1, currency="GBP", destination="GB", price="33", shipping_rate={"value": "2", "currency": "GBP"})
        add(session, 2, currency="GBP", destination="GB", price="36", model="M51", shipping_rate=second)
        yield label, session


async def evaluate(page, origin, identifier, session):
    from test_shopping_verification import runner
    from test_offer_observations import TITLE
    from app.research.publication import publishable

    result = await session.run()
    assert publishable(runner(session, result), time.time())
    assert not result["metrics"]["model_calls"]
    receipt = result["verification"]["shopping"]
    evidence = result.pop("evidence")
    result.pop("search_results")
    task = {"id": "t", "status": "completed", "mode": "shopping",
            "question": {"question": session.question.question}, "result": result}
    paths = {
        "/providers": {"enabled": True, "model_configured": False, "providers": []},
        "/conversations": {"total": 1, "items": [{"id": "c", "title": "Market comparison"}]},
        "/conversations/c": {"id": "c", "total": 1, "messages": [task]},
        "/tasks/t/evidence": {"items": evidence, "total": len(evidence)},
    }
    loaded = []

    async def local(route):
        parsed = urlsplit(route.request.url)
        if parsed.netloc != urlsplit(origin).netloc or route.request.method != "GET":
            return await route.abort()
        if parsed.path.startswith("/api/"):
            path = parsed.path.removeprefix("/api/research/v1")
            loaded.append(path)
            return await route.fulfill(json=paths[path]) if path in paths else await route.abort()
        return await route.continue_()

    await page.route("**/*", local)
    await page.add_init_script("sessionStorage.setItem('adbot-token', crypto.randomUUID())")
    await page.goto(origin + "/research")
    await page.get_by_role("button", name="Market comparison").click()
    section = page.get_by_role("region", name="Product comparison")
    table = section.get_by_role("table")
    await table.wait_for()
    rows = await table.locator("tbody tr").all_inner_texts()
    body = await section.inner_text()
    lazy = "/tasks/t/evidence" not in loaded
    await page.get_by_text("Sources and evidence (2)").click()
    await page.get_by_role("region", name="Claim review").wait_for()
    review = await page.get_by_role("region", name="Claim review").inner_text()
    checks = {
        "no_eager_evidence": lazy and loaded.count("/tasks/t/evidence") == 1,
        "contained": await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
    }
    if receipt["offer_conflicts"]:
        assert identifier in {"availability", "condition", "price"}
        row, = [text for text in rows if TITLE in text]
        checks.update({
            "dispute_by_field": "conflicting " + identifier in row.lower(),
            "no_false_fit": "requirements met" not in row.lower() and "within budget" not in row.lower(),
            "named_conflict_in_sources": "conflicting " + identifier in review.lower(),
        })
        if identifier == "availability":
            checks["no_unqualified_stock"] = "In stock" not in row
    if identifier == "interval":
        checks["interval_fit"] = all("Within budget" in row for row in rows)
        checks["interval_bounds"] = "above EUR 20" in body and "below EUR 40" in body
    if identifier == "delivery":
        checks["selected_set"] = "GBP 74" in body and "under GBP 75" in body
        checks["freight"] = "GBP 2 delivery" in body and "GBP 3 delivery" in body
    if identifier in {"shortfall", "unknown"}:
        checks["shortfall"] = "1 more needed" in body
        checks["subtotal_only"] = "Partial subtotal" in body and "Within budget" not in body
    if identifier == "unknown":
        checks["unknown_charge"] = "Cost unverified" in body
    return {"case": identifier, "outcome": result["verification"]["outcome"],
            "selected": receipt["verified"], "checks": checks, "comparison": body,
            "pass": all(checks.values())}


async def main(origin):
    cases = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            for identifier, session in fixtures():
                page = await browser.new_page(viewport={"width": 390, "height": 844})
                try:
                    cases.append(await evaluate(page, origin, identifier, session))
                finally:
                    await page.close()
        finally:
            await browser.close()
    print(json.dumps({"passed": sum(c["pass"] for c in cases), "cases": cases}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(main(f"http://127.0.0.1:{parser.parse_args().port}"))
