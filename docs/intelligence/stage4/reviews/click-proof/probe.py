"""Independent worker controls on an authorized loopback site."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import json
import os

import pytest

from app.agent.model import ModelClient, ModelError
from test_agent import agent_config, claim, execute, new_task  # noqa: F401


@pytest.mark.browser
@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "valid_delayed",
        "hidden",
        "transparent",
        "error",
        "busy",
        "aria_conflict",
        "aria_duplicate",
        "mixed",
        "cancelled",
        "duplicate",
        "samepage",
        "sameurl",
        "blocked",
    ],
)
async def test_click_confirmation(client, agent_config, monkeypatch, case):  # noqa: F811
    title = "<title>Red Rock</title>"
    page = title + "<h1>Red Rock</h1>"
    landing = {
        "hidden": title + "<h1 hidden>Red Rock</h1><p>Red Rock</p><p>Temporary page</p>",
        "transparent": title + '<h1 style="opacity:0">Red Rock</h1><p>Temporary page</p>',
        "error": page + "<p>404 Page not found</p>",
        "busy": title + '<main aria-busy="true"><h1>Red Rock</h1><p>Loading...</p></main>',
        "mixed": page + "<h4>403 Forbidden</h4>",
        "blocked": page + '<p role="alert">Access denied</p>',
    }.get(case, page)
    first = '<title>Travel</title><a href="/view">Trail map</a>'
    if case == "aria_conflict":
        first = '<title>Travel</title><a href="/view" aria-label="Trail map">Lake map</a>'
    if case == "aria_duplicate":
        first += '<a href="/other" aria-label="Lake map">Trail map</a>'
    if case == "duplicate":
        first += '<a href="/other">Trail map</a>'
    if case == "sameurl":
        first = page + '<a href="/">Trail map</a>'
    if case == "samepage":
        first = """<title>Travel</title><a href="/view" onclick="event.preventDefault();history.pushState({},'','/view');document.title='Red Rock';document.body.innerHTML='<h1>Red Rock</h1>'">Trail map</a>"""
    if case == "cancelled":
        first = """<title>Travel</title><a href="/view" onclick="event.preventDefault()">Trail map</a>"""
    visits = []
    calls = []

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            visits.append(self.path)
            body = {"/": first, "/view": landing, "/robots.txt": "User-agent: *\nAllow: /"}.get(self.path, "")
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())

    async def decide(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if kind != "decide" or calls == ["decide"] and case == "valid_delayed":
            raise ModelError("Unavailable")
        target = next(e for e in payload["current_page"]["elements"] if e["role"] == "link")
        return schema(
            decision="CLICK",
            target={"element_id": target["element_id"]},
            confidence=1,
            observation="Trail map",
            reason="Visit trail",
            expected_result="Open map",
        )

    monkeypatch.setattr(ModelClient, "request", decide)
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        monkeypatch.setattr(agent_config, "fixture_port", server.server_port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            reply = client.post(
                "/api/websites",
                json=dict(
                    name="Travel",
                    authorized=True,
                    allowed_domains=["127.0.0.1"],
                    base_url=f"http://127.0.0.1:{server.server_port}/",
                    configuration=dict(max_duration_seconds=60, delay_seconds=0.1),
                ),
            )
            assert reply.status_code == 201
            task = new_task(
                client,
                reply.json(),
                "Click the trail map once and confirm the Red Rock page opens.",
                mode="autonomous",
                memory_enabled=False,
                max_steps=5,
            )
            await execute(*claim())
        finally:
            server.shutdown()
            thread.join(3)
    base = "/api/agent/tasks/" + task["id"]
    state = client.get(base).json()
    steps = client.get(base + "/steps").json()["items"]
    result = dict(
        case=case,
        status=state["status"],
        calls=calls,
        visits=visits,
        steps=[[s["decision"].get("decision"), s["status"]] for s in steps],
    )
    with open(os.environ["CLICK_AUDIT"], "a") as fp:
        print(json.dumps(result, separators=(",", ":")), file=fp)
    assert visits.count("/view") <= 1
    if case in {"valid", "valid_delayed"}:
        assert state["status"] == "completed" and visits.count("/view") == 1
    else:
        assert state["status"] == "failed"
    if case in {"aria_duplicate", "aria_conflict", "duplicate"}:
        assert "/view" not in visits and "/other" not in visits
