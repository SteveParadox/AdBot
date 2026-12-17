"""Browser and API checks isolated on ephemeral, authorized loopback origins."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from playwright.async_api import async_playwright
import pytest

from app.agent.structure import READ_STRUCTURE
from app.config import settings
from app.jobs import claim
from app.worker import execute

pytestmark = pytest.mark.browser


@pytest.fixture
def site(monkeypatch):
    routes = {}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.command, self.path))
            responder = routes.get(self.path)
            self.send_response(200 if responder else 404)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.send_header("Cache-control", "no-store")
            self.end_headers()
            if responder:
                self.wfile.write(responder().encode())

        do_POST = do_PATCH = do_PUT = do_DELETE = do_GET

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(settings(), "fixture_port", server.server_address[1])
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            routes["/robots.txt"] = lambda: "User-agent: *\nAllow: /\n"
            yield f"http://127.0.0.1:{server.server_address[1]}", routes, requests
        finally:
            server.shutdown()
            thread.join()


async def perform(client, site, objective, **overrides):
    base = site[0]
    target = client.post("/api/websites", json={
        "base_url": base + "/start", "name": "Regional register", "authorized": True,
        "allowed_domains": ["127.0.0.1"],
        "configuration": {"max_pages": 8, "max_duration_seconds": 100, "delay_seconds": 0.1,
                          "screenshots": False, "excluded_patterns": [base + "/denied*"]},
    })
    assert target.status_code == 201
    created = client.post("/api/agent/tasks", json={
        "website_id": target.json()["id"], "objective": objective, "mode": "autonomous",
        "allow_search_input": False, "allow_form_input": False, "allow_downloads": False,
        "max_steps": 15, "memory_enabled": False, "session_persistence": False,
        **overrides,
    })
    assert created.status_code == 201, created.json().get("detail")
    task_id = created.json()["id"]
    pair = claim()
    assert pair and pair[0] == task_id
    await execute(*pair)
    saved = client.get("/api/agent/tasks/" + task_id).json()
    assert saved["model_calls"] == saved["prompt_tokens"] == saved["completion_tokens"] == 0
    return saved


def markup(*rows, links=""):
    body = "".join("<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>" for row in rows)
    return (f"<main><h1>Transducers</h1><table><thead><tr><th>Serial</th><th>Range</th>"
            f"<th>Category</th></tr></thead><tbody>{body}</tbody></table>{links}</main>")


TASK = "Find 2 distinct transducers where Range >= 50 and Category is Active. Include Serial, Range and Category."


async def test_mixed_unit_inventory_and_exclusions_use_the_entity_column(client, site):
    _, routes, requests = site
    routes["/start"] = lambda: markup(
        ("B", "57 mW", "Active"), ("C", "54 MW", "Disabled temporarily"), ("D", "85 MW", "Active"),
        ("E", "95 MW", "Pending"), ("F", "85 MW", "Running"), ("G", "60", "Active"),
    )
    task = ("Find 2 transducers where Range >= 50 and Category is not Disabled. "
            "Include Range, Category and Serial. Measure Range in MW.")
    saved = await perform(client, site, task)
    assert saved["status"] == "completed", saved["error_message"]
    result = saved["result"]
    assert result["report"]["identity_column"] == "Serial"
    assert [r["identity"] for r in result["structured_records"]] == ["D", "F"]
    assert all(method == "GET" for method, _ in requests)


async def test_monitor_tracks_a_unit_change_in_the_first_returned_field(client, site):
    _, routes, _ = site
    values = iter(("45 mW", "45 MW"))
    routes["/start"] = lambda: markup(("A", next(values), "Active"), ("B", "45 MW", "Active"))
    task = ("Find 2 transducers where Category is Active. Include Range, Serial and Category. "
            "Recheck once for changes.")
    saved = await perform(client, site, task)
    assert saved["status"] == "completed", saved["error_message"]
    result = saved["result"]
    change, = result["report"]["changes"]
    assert change == {"identity": "A", "field": "Range", "before": "45 mW", "after": "45 MW",
                      "evidence_ids": [e["id"] for e in result["evidence"]]}


async def test_observed_pagination_reconciles_duplicates_and_blocks_injected_actions(client, site):
    _, routes, requests = site
    routes["/start"] = lambda: markup(
        ("X-4", "70", "Active"), ("X-7", "49", "Active"),
        links=('<a href="/denied">Transducers</a><a href="/submit">Transducers</a>'
               '<a href="/one?session=429">Transducers</a><a href="/other" rel="next">Next</a>'
               '<form action="/send" method="post"><button>Transducers</button></form>'),
    )
    routes["/other"] = lambda: markup(("X-4", "70", "Active"), ("X-8", "50", "Active"))
    saved = await perform(client, site, TASK)
    assert saved["status"] == "completed", saved["error_message"]
    assert saved["execution"]["unique_records"] == 3
    assert saved["execution"]["matched_records"] == 2
    assert "report_capture" not in saved["memory"] and "report_recheck_step" not in saved["memory"]
    result = saved["result"]
    assert result["report"]["duplicates"] == 1
    assert result["report"]["sources"] == 2
    assert {row["identity"] for row in result["structured_records"]} == {"X-4", "X-8"}
    assert {r["id"] for r in result["evidence"]} == {
        f"capture-{row['step_id']}" for row in result["structured_records"]
    }
    assert not any(method != "GET" or url in {"/denied", "/submit", "/send", "/one?session=429"}
                   for method, url in requests)


async def test_shortfall_survives_worker_finalization_without_success(client, site):
    _, routes, _ = site
    routes["/start"] = lambda: markup(("X-4", "70", "Active"), ("X-7", "48", "Active"))
    saved = await perform(client, site, TASK)
    assert saved["status"] == "failed" and saved["result"]["partial"]
    assert saved["result"]["verification"]["complete"] is False
    assert [row["identity"] for row in saved["result"]["structured_records"]] == ["X-4"]


@pytest.mark.parametrize("observed,complete", [("81", True), ("48", False)])
async def test_recheck_requires_both_observations_and_withholds_stale_records(client, site, observed, complete):
    _, routes, requests = site
    readings = iter(("54", observed))
    routes["/start"] = lambda: markup(("X-4", "70", "Active"), ("X-7", next(readings), "Active"))
    saved = await perform(client, site, TASK + " Recheck once and report verified changes.")
    assert requests.count(("GET", "/start")) == 2
    assert (saved["status"] == "completed") is complete
    result = saved["result"]
    if complete:
        change, = result["report"]["changes"]
        assert change["identity"] == "X-7" and change["before"] == "54" and change["after"] == observed
        assert change["evidence_ids"] == [e["id"] for e in result["evidence"]]
        assert result["evidence"][0]["step_id"] < result["evidence"][1]["step_id"]
    else:
        assert result["partial"] and not result["report"]["changes"]
        assert [row["identity"] for row in result["structured_records"]] == ["X-4"]


async def test_structural_capture_rejects_ambiguous_or_hidden_column_origins():
    page_html = markup(("Q", "58", "Active"), ("U", "80", "Inactive"))
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            page = await browser.new_page()
            options = {"nodes": 1200, "rows": 100, "report": True}
            await page.set_content(page_html)
            assert len(await page.evaluate(READ_STRUCTURE, options)) == 1
            for changed in (
                page_html.replace(">Range</th>", " hidden>Range</th>"),
                page_html.replace("<td>58", '<td aria-label="Category">58'),
                page_html.replace("<td>58", '<td colspan="2">58'),
                page_html.replace("<td>58", '<td style="opacity:0">58'),
                page_html.replace("<td>58", '<td aria-hidden="true">58'),
                page_html.replace("<td>58", "<td><span hidden>Dishonest</span>58"),
                page_html.replace("<td>58", '<td><span style="opacity:0">58</span>'),
                page_html.replace("<td>58", '<td><span style="display:none">-</span>58'),
                page_html.replace("<td>58", '<td><span aria-label="0">58</span>'),
                page_html.replace("<td>58", '<td><a href="mailto:other@example.net">desk@example.net</a>'),
                page_html.replace("<h1>", '<h1 style="opacity:0">'),
            ):
                await page.set_content(changed)
                assert await page.evaluate(READ_STRUCTURE, options) == []
        finally:
            await browser.close()
