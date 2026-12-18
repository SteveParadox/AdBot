"""Independent production-build check. Every request is fulfilled locally or aborted."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


def damaged(fixtures):
    """These are client resilience checks, separate from actual service results."""
    for issue in ("sold_out", "opposite_graph", "empty_time", "broken_conflict", "bad_cost", "missing_variant",
                  "duplicate", "no_receipt", "expired", "lower_amount", "wrong_mode", "cancelled"):
        case = deepcopy(fixtures["delivery"])
        conversation = case["conversation"]
        job = conversation["messages"][0]
        conversation["id"] = conversation["title"] = job["id"] = job["conversation_id"] = issue
        result = job["result"]
        item = result["products"][0]
        if issue == "sold_out":
            item["availability"] = "Sold out"
        if issue == "opposite_graph":
            result["evidence_graph"]["objective_checks"]["shopping"].update(verified=0, shortfall=2, evidence_ids=[])
        if issue == "empty_time":
            item["last_verified"] = item["offer_observed_at"] = None
            for source in result["sources"]:
                if source["id"] == item["source_id"]:
                    source["retrieved_at"] = None
        if issue == "broken_conflict":
            result["evidence_graph"]["conflicts"] = [{"reason": "offer_price", "evidence": None}]
        if issue == "bad_cost":
            item["purchase_cost"]["amount"] = "not-money"
        if issue == "missing_variant":
            item["variant"] = None
        if issue == "duplicate":
            result["products"].append(item)
        if issue == "no_receipt":
            result.pop("verification")
        if issue == "expired":
            item["offer_freshness"] = "stale_or_unknown"
        if issue == "lower_amount":
            result["verification"]["shopping"]["selected_total"]["amount"] = "69.98"
        if issue == "wrong_mode":
            job["mode"] = "quick"
        if issue == "cancelled":
            job["status"] = "cancelled"
        yield issue, case


def run(browser, root, fixtures, real):
    origin = "http://127.0.0.1"
    history = [{"id": label, "title": label} for label in fixtures]
    reads = Counter()
    blocked = []
    errors = []
    delayed, offsets = [], []
    lifecycle = False
    page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
    page.set_default_timeout(10000)
    page.on("pageerror", lambda error: errors.append(error.name))

    def local(route):
        req = route.request
        path = urlsplit(req.url).path
        if req.method != "GET" or not req.url.startswith(origin + "/"):
            blocked.append(req.method)
            return route.abort()
        if path == "/research":
            return route.fulfill(path=root / "index.html")
        if path.startswith("/assets/") and Path(path).name == path[8:]:
            return route.fulfill(path=root / "assets" / Path(path).name)
        relative = path.removeprefix("/api/research/v1/")
        if relative == "providers":
            return route.fulfill(json={"enabled": True, "providers": [], "model_configured": False})
        if relative == "conversations":
            return route.fulfill(json={"items": history, "total": len(history)})
        if relative.startswith("conversations/"):
            return route.fulfill(json=fixtures[relative.split("/")[1]]["conversation"])
        if relative.startswith("tasks/") and relative.endswith("/evidence"):
            name = relative.split("/")[1]
            reads[name] += 1
            quotes = fixtures[name]["quotes"]
            if lifecycle and name == "availability":
                delayed.append(route)
                return
            if lifecycle and name == "condition":
                query = parse_qs(urlsplit(req.url).query)
                offset = int(query["offset"][0])
                offsets.append(offset)
                items = quotes["items"][:1] if offset == 0 else quotes["items"][offset:]
                return route.fulfill(json={**quotes, "items": items})
            return route.fulfill(json=quotes)
        blocked.append("unknown")
        return route.abort()

    page.route("**/*", local)
    page.add_init_script("sessionStorage.setItem('adbot-token', crypto.randomUUID())")
    page.goto(origin + "/research")
    comparison = page.get_by_role("region", name="Product comparison")
    for label, fixture in fixtures.items():
        button = page.get_by_role("button", name=label, exact=True)
        button.click()
        page.wait_for_function("""id => !!document.querySelector('button[aria-current="page"]') &&
          document.querySelector('button[aria-current="page"]').textContent === id ||
          !document.querySelector('#root > *')""", arg=label)
        if errors:
            print(label, "render_error", errors[0], flush=True)
            assert not real
            errors.clear()
            page.reload()
            continue
        expect(comparison).to_be_visible()
        text = comparison.inner_text()
        rows = comparison.locator("tbody tr").all_inner_texts()
        selected = [i for i, row in enumerate(rows) if "Selected at review" in row]
        if not real:
            print(label, "selected", len(selected), "table_subtotal", "Selected subtotal" in text,
                  "note_subtotal", "Verified subtotal" in page.locator("article").inner_text(), flush=True)
            continue
        assert reads[label] == 0 and page.locator(".research-sources[open]").count() == 0
        output = fixture["conversation"]["messages"][0]["result"]
        receipt = output.get("verification", {}).get("shopping")
        products = output["products"]
        selected_ids = {products[i]["evidence_id"] for i in selected}
        assert selected_ids == set(receipt["evidence_ids"] if receipt else []), label
        if receipt:
            unit = receipt["unit"] if receipt["verified"] != 1 else receipt["unit"][:-1]
            assert f"{receipt['verified']} {unit} selected" in text
            if receipt["shortfall"]:
                assert f"{receipt['shortfall']} more needed" in text
            if receipt["maximum"]:
                assert f"Maximum {receipt['maximum']}" in text
        else:
            assert "Selection unverified" in text and "Within budget" not in text
        assert ("Partial result" in page.locator("article").inner_text()) == (output["quality"] == "partial")
        for i, row in enumerate(rows):
            if i not in selected:
                assert "Within budget" not in row and "Observed requirements met" not in row
        if label == "bad_input_price":
            assert "Price unverified" in text and "7e1" not in text
        if label in ("unknown_fee", "restricted_free"):
            assert "Cost unverified" in text
        if label == "delivery":
            assert "GBP 1.01 delivery" in text and "GBP 1.64 delivery" in text
        if label in ("current_priced", "basis_priced", "control_interval", "control_priced"):
            assert text.count("Within budget") == 2 and "above EUR 30.01 and below EUR 45" in text
        if label in ("unknown_fee", "boundary", "delivery", "assignment"):
            total = {"delivery": "69.99", "assignment": "44"}.get(label, "29.18")
            prefix = "Partial subtotal" if label in ("unknown_fee", "boundary") else "Selected subtotal"
            assert prefix in text and total in text and "Within budget" not in text
        sources = {s["id"]: s for s in output["sources"]}
        hrefs = comparison.locator("tbody th a").evaluate_all("els => els.map(a => a.href)")
        assert hrefs == [sources[p["source_id"]]["url"] for p in products]
        assert comparison.locator("a:not([rel~='noopener']),a:not([rel~='noreferrer'])").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), label
        if label in ("current_price", "basis_price", "price_price", "availability", "condition", "uncited"):
            field = label if label in ("condition", "availability") else "price"
            issue = "Conflicting " + field
            disputed, = [row for row in rows if issue in row]
            assert "Within budget" not in disputed and "Selected at review" not in disputed
            summary = page.locator(".research-sources > summary").filter(has_text="Sources and evidence")
            summary.focus()
            page.keyboard.press("Enter")
            review = page.get_by_role("region", name="Claim review")
            expect(review).to_be_visible()
            conflict = review.locator(".research-partial").filter(has_text=issue)
            expect(conflict).to_have_count(1)
            quote_ids = receipt.get("offer_conflicts") or {
                k: {"price": v} for k, v in receipt["price_conflicts"].items()}
            key, = quote_ids
            quotes = {item["id"]: item["quote"] for item in fixture["quotes"]["items"]}
            expected = [quotes[k] for k in [key, *quote_ids[key][field]]]
            assert conflict.locator("blockquote").all_text_contents() == expected
            assert reads[label] == 1
            for entry in conflict.locator("summary").all():
                entry.focus()
                page.keyboard.press("Enter")
            assert conflict.locator("blockquote:visible").count() == len(expected)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            summary.focus()
            page.keyboard.press("Space")
            page.keyboard.press("Space")
            assert reads[label] == 1
        if label == "restricted_free":
            card = comparison.locator("details").nth(1)
            card.locator("summary").focus()
            page.keyboard.press("Enter")
            print("fee details", " ".join(card.inner_text().split()), flush=True)
        if label in ("length", "delivery"):
            group = comparison.get_by_role("group", name="Offer table", exact=False)
            for width in (320, 390, 768, 1280):
                page.set_viewport_size({"width": width, "height": 844})
                group.focus()
                page.keyboard.press("Home")
                page.keyboard.press("ArrowRight")
                values = group.evaluate("""async el => {
                  await new Promise(r => setTimeout(r, 300));
                  const col = el.querySelector('tbody th');
                  return [innerWidth, document.documentElement.scrollWidth, el.clientWidth,
                    el.scrollWidth, Math.round(col.offsetWidth), getComputedStyle(col).position,
                    el.scrollLeft > 0, document.activeElement === el]
                }""")
                print("layout", label, values, flush=True)
                assert values[1] <= values[0] and values[-1]
                assert values[2] == values[3] or values[-2]
            page.set_viewport_size({"width": 390, "height": 844})
        print(label, "witnesses", selected, "evidence_fetches", reads[label], flush=True)
    if real:
        # Reopen two real conversations with one delayed response, then a shorter
        # synthetic first evidence page. The first task must not supply a quote
        # to the second, even when both tasks use the same publisher and product.
        lifecycle = True
        page.get_by_role("button", name="availability", exact=True).click()
        expect(comparison).to_contain_text("Conflicting availability")
        summary = page.locator(".research-sources > summary").filter(has_text="Sources and evidence")
        with page.expect_request("**/tasks/availability/evidence?*"):
            summary.click()
        expect(page.get_by_text("Loading evidence…")).to_be_visible()
        page.get_by_role("button", name="condition", exact=True).click()
        expect(comparison).to_contain_text("Conflicting condition")
        assert len(delayed) == 1 and page.locator(".research-sources[open]").count() == 0
        delayed.pop().fulfill(json=fixtures["availability"]["quotes"])
        summary.click()
        review = page.get_by_role("region", name="Claim review")
        expect(review).to_be_visible()
        assert offsets == [0, 1] and reads["condition"] == 3
        quotes = review.locator("blockquote").all_text_contents()
        assert any("is refurbished." in q for q in quotes) and all("is sold out." not in q for q in quotes)
        page.evaluate("window.dispatchEvent(new CustomEvent('adbot:auth-expired'))")
        expect(page.get_by_role("link", name="Connect workspace")).to_be_visible()
        assert page.locator("article").count() == 0
        print("lifecycle delayed response isolated, evidence offsets", offsets, "workspace expiry cleared history")
    assert not blocked and not errors
    print("real" if real else "damaged", "requests_off_origin_or_unexpected", len(blocked))
    page.close()


if __name__ == "__main__":
    root = Path(sys.argv[1])
    data = {}
    for name in ("current", "basis", "price", "legacy", "control"):
        data.update(json.loads((root / f"{name}.json").read_text()))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking"])
        try:
            print("Chromium", browser.version, flush=True)
            run(browser, root / "assets", data, True)
            run(browser, root / "assets", dict(damaged(data)), False)
        finally:
            browser.close()
