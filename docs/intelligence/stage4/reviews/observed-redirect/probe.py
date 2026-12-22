"""Exercise the task API and real browser with local documents and fixed proposals."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit
import json
import os

import pytest

from app.agent.runner import AgentRunner
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, new_task  # noqa: F401


@pytest.mark.browser
@pytest.mark.parametrize(
    "case",
    [
        "heading_ok",
        "heading_conflict",
        "explicit_heading_conflict",
        "shared_ok",
        "shared_wrong",
        "mismatched",
        "disjoint_direct",
        "disjoint_redirect",
        "named_direct",
        "named_redirect",
        "explicit",
        "current_direct",
        "current",
        "qualified",
        "different",
        "append",
        "direct",
        "remove",
        "history",
        "other",
        "chain",
        "query",
        "fragment",
        "wrong",
    ],
)
async def test_read(client, agent_config, monkeypatch, case):  # noqa: F811
    base = "/station/snow-hill" if case == "qualified" else "/stations/snow-hill"
    fact = "Elevation: 1976 metres" if case == "current" else "Opened: 1976"
    objective = {
        "qualified": "Open the Snow Hill station page. When was Snow Hill opened?",
        "current": "Visit Snow Hill. What is the current elevation of Snow Hill?",
    }.get(
        case,
        "Visit the Snow Hill station. When was Snow Hill opened?"
        if os.getenv("QUALIFIER")
        else "Visit Snow Hill. When was Snow Hill opened?",
    )
    if case in ("explicit", "current_direct"):
        objective = "Visit Snow Hill. What is the current elevation of Snow Hill?"
        if case == "explicit":
            fact = "The current elevation of Snow Hill is 1976 metres."
        else:
            fact = "Elevation: 1976 metres"
    if case.startswith(("disjoint_", "named_")):
        objective = (
            "Visit Snow Hill. When was it opened?"
            if case.startswith("disjoint_")
            else "Visit Snow Hill. When was Snow Hill opened?"
        )
        fact = "East Lake was opened in 1976."
    if case in ("shared_wrong", "mismatched"):
        objective = "Visit Snow Hill. When was it opened?"
        fact = "East Lake was opened in 1976."
    if case.startswith("heading_"):
        objective = "Visit Snow Hill. When was it opened?"
    source, final = (base + "/", base) if case == "remove" else (base, base + "/")
    visits = []
    calls = []

    class Local(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = self.path
            visits.append(path)
            hop = {"chain": "/jump", "other": "/elsewhere", "query": final + "?x=2", "fragment": final + "#x"}.get(
                case, final
            )
            if (
                path == source
                and case not in {"direct", "current_direct", "history", "disjoint_direct", "named_direct"}
            ) or path == "/jump":
                self.send_response(308 if case == "remove" else 301)
                self.send_header("Location", final if path == "/jump" else hop)
                self.end_headers()
                return
            title = (
                "North Hill"
                if case == "wrong"
                else ("East Lake" if case == "different" or case.startswith(("disjoint_", "named_")) else "Snow Hill")
            )
            heading = (
                "East Lake"
                if case in {"shared_wrong", "mismatched", "heading_conflict", "explicit_heading_conflict"}
                else title
            )
            if case.startswith("shared_"):
                title = "Stations"
            html = f"<title>{title}</title><main><h1>{heading}</h1><p>{fact}</p></main>"
            if path == "/":
                html = f'<title>Stations</title><main><a href="{source}">Snow Hill</a></main>'
            elif path == "/robots.txt":
                html = "User-agent: *\nAllow: /"
            elif case == "history":
                html += f"<script>history.replaceState(null,'','{final}')</script>"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
            self.end_headers()
            self.wfile.write(html.encode())

    async def respond(self, purpose, payload, schema, *args, **kwargs):
        calls.append(purpose)
        if purpose == "synthesize":
            if "evidence" in payload:
                return schema(
                    claims=[dict(text=fact, evidence_ids=[e["id"]]) for e in payload["evidence"] if e["quote"] == fact]
                )
            return schema(numbers=[e["number"] for e in payload["excerpts"] if e["quote"] == fact])
        if purpose == "verify":
            ids = [c["evidence_ids"][0] for c in payload["claims"]]
            return schema(
                complete=True,
                explanation="Literal field",
                checks=[dict(criterion=c, met=True, evidence_ids=ids) for c in payload["success_criteria"]],
            )
        if purpose == "decide":
            return schema(
                decision="FAIL",
                observation="Unresolved",
                reason="No source",
                confidence=1,
                expected_result="Stop",
                text="Unresolved",
            )
        raise AssertionError(purpose)

    monkeypatch.setattr(AgentRunner, "ask_model", respond)
    with ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        monkeypatch.setattr(agent_config, "fixture_port", server.server_port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            reply = client.post(
                "/api/websites",
                json=dict(
                    name="Stations",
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
                objective,
                mode="autonomous",
                allow_form_input=False,
                allow_search_input=False,
                allow_downloads=False,
                memory_enabled=False,
                max_steps=3,
            )
            await execute(*claim())
        finally:
            server.shutdown()
            thread.join(3)
    root = "/api/agent/tasks/" + task["id"]
    saved = client.get(root).json()
    steps = client.get(root + "/steps").json()["items"]
    cited = [
        (urlsplit(r["url"]).path, r["quote"], r["verification_status"])
        for r in (saved.get("result") or {}).get("evidence", [])
    ]
    with open(os.environ["READ_LOG"], "a") as fp:
        print(
            json.dumps(
                dict(
                    case=case,
                    status=saved["status"],
                    visits=visits,
                    calls=calls,
                    cited=cited,
                    steps=[[s["decision"].get("decision"), s["status"]] for s in steps],
                )
            ),
            file=fp,
        )
    if case in {
        "heading_ok",
        "shared_ok",
        "direct",
        "append",
        "remove",
        "qualified",
        "current",
        "explicit",
        "current_direct",
    }:
        assert saved["status"] == "completed", saved.get("error_message")
        assert cited == [(source if case in {"direct", "current_direct"} else final, fact, "verified")]
    else:
        assert saved["status"] == "failed" and not cited
