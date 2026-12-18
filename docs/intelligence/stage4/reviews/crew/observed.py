"""Exercise READ_RESEARCH and retention on a changing, loopback catalog."""
import asyncio
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import start  # noqa: E402


class Catalog(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"<!doctype html><title>Catalog</title><main></main>")

    def log_message(self, *_):
        return


async def check(page, address, case, *, heading=True, label=True, fragment=False):
    from app.agent.research import READ_RESEARCH, capture_evidence, ranked_chunks, terms

    entities = ["Palm West", "Palm East"]
    objective = "Compare Palm West and Palm East on price."
    await page.goto(address)
    observed, added, seen = [], [], []
    for step, (owner, amount) in enumerate(zip([*entities, entities[1], entities[1]],
                                             ["45", "45", "32", "32"], strict=True), 1):
        quote = ("Price: €" + amount if label else
                 "Palm costs €" + amount + ". This is a published figure.")
        markup = (f"<h1>{escape(owner)}</h1>" if heading else "") + f"<p>{escape(quote)}</p>"
        marker = "#" + owner.replace(" ", "-") if fragment else ""
        await page.evaluate("""([owner, html, marker]) => {
            document.title = owner;
            document.querySelector('main').innerHTML = html;
            if (marker) location.hash = marker;
        }""", [owner, markup, marker])
        chunks = await page.evaluate(READ_RESEARCH, sorted(terms(objective))[:100])
        title = await page.title()
        seen.append(any(c["quote"] == quote for c in chunks))
        ranked = ranked_chunks(chunks, objective, title, entities, ["price"])
        observation = {"url": page.url, "title": title, "http_status": 200, "research_chunks": ranked}
        added.append(capture_evidence(observation, observed, step, entities, ["price"]))
    return {"name": case, "added": added, "read": seen, "unique_refs": len({r["id"] for r in observed}),
            "ok": all(seen) and added == [1, 1, 1, 0] and len({r["id"] for r in observed}) == 3}


async def run(address):
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            outputs = [
                await check(page, address, "named_field"),
                await check(page, address, "title_field", heading=False),
                await check(page, address, "title_fragment", heading=False, fragment=True),
                await check(page, address, "declared_heading", label=False),
                await check(page, address, "declared_title", label=False, heading=False),
            ]
            print(json.dumps(outputs, indent=2))
        finally:
            await browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-dynamic-") as directory:
        engine = start(directory)
        try:
            with ThreadingHTTPServer(("127.0.0.1", 0), Catalog) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    asyncio.run(run(f"http://127.0.0.1:{server.server_port}/"))
                finally:
                    server.shutdown()
                    thread.join(5)
        finally:
            engine.dispose()
