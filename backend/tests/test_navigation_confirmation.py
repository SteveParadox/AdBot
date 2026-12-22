"""A real browser may have navigated before a verifier goes offline."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from app.agent.model import ModelClient, ModelError
from test_agent import agent_config, claim, execute, new_task  # noqa: F401

GOAL = "Click the new exhibit for Harbor Glass once and verify that the Harbor Glass landing page opens."


@pytest.mark.browser
@pytest.mark.parametrize("case", [
    "plain", "event", "retry", "wrong", "modal", "redirect", "stale", "unavailable", "concealed", "switch",
    "blocked", "ready", "busy", "subheading", "aria_conflict", "aria_duplicate",
])
async def test_after_click_provider_failure(client, agent_config, monkeypatch, case):  # noqa: F811
    visits = []
    calls = []
    goal = GOAL
    link = '<a href="/exhibit">Harbor Glass — New Exhibit</a>'
    landing = "<title>Harbor Glass</title><h1>Harbor Glass landing page</h1>"
    if case == "event":
        # The landing server distinguishes a trusted click from URL navigation.
        goal = "Click the mock ad for River Books once and verify that the River Books landing page opens."
        link = """<a href="/weather">Weather</a><aside aria-label="Sponsored"><p>Advertisement</p>
        <a href="/exhibit" onclick="if(event.isTrusted) document.cookie='clicked=yes; SameSite=Strict'">
        River Books — Mock Ad</a></aside>"""
        landing = "<title>River Books</title><h1>River Books landing page</h1><p>Welcome to River Books.</p>"
    elif case == "aria_conflict":
        link = '<a href="/exhibit" aria-label="Harbor Glass — New Exhibit">Another Exhibit</a>'
    elif case == "aria_duplicate":
        link += '<a href="/other" aria-label="Another Exhibit">Harbor Glass — New Exhibit</a>'
    elif case == "blocked":
        landing += "<p>404 Page not found</p>"
    elif case == "subheading":
        landing += "<h4>403 Forbidden</h4>"
    elif case == "busy":
        landing = '<main aria-busy="true">' + landing + "</main>"
    elif case == "ready":
        landing += "<p>Our talk explains how to fix 403 Forbidden errors.</p>"
    elif case == "wrong":
        landing = "<title>Harbor Glass</title><h1>Glass Harbor</h1>"
    elif case == "modal":
        landing += "<dialog><h1>Harbor Glass landing page</h1></dialog><script>document.querySelector('dialog').showModal()</script>"
    elif case == "concealed":
        landing = ("<title>Harbor Glass</title><h1 hidden>Harbor Glass landing page</h1>"
                   "<p>Harbor Glass landing page</p><p>Document not found</p>")
    elif case == "switch":
        landing += "<script>setTimeout(()=>document.title='Error',1)</script>"
    elif case == "stale":
        landing += "<h1>Content withdrawn</h1>"

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/exhibit" and "clicked=yes" in self.headers.get("Cookie", ""):
                visits.append("trusted_click")
            visits.append(self.path)
            if case == "redirect" and self.path == "/exhibit":
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()
                return
            body = {
                "/": "<title>Gallery</title>" + link,
                "/robots.txt": "User-agent: *\nAllow: /",
                "/exhibit": landing,
                "/elsewhere": landing,
            }.get(self.path, "")
            self.send_response(503 if case == "unavailable" and self.path == "/exhibit" else 200 if body else 404)
            kind = "text/plain" if self.path == "/robots.txt" else "text/html"
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())

    async def predict(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if case == "retry" and len(calls) == 1:
            raise ModelError("Temporary failure before any interaction")
        if calls == ["decide"] * (2 if case == "retry" else 1):
            target = next(e for e in payload["current_page"]["elements"] if e["role"] == "link" and e["name"] != "Weather")
            return schema(decision="CLICK", target={"element_id": target["element_id"]}, confidence=1,
                          observation="Exhibit link", reason="Inspect exhibit", expected_result="Open the exhibit")
        raise ModelError("Generation unavailable")

    monkeypatch.setattr(ModelClient, "request", predict)
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        monkeypatch.setattr(agent_config, "fixture_port", server.server_port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            reply = client.post("/api/websites", json=dict(
                name="Gallery", authorized=True, allowed_domains=["127.0.0.1"],
                base_url=f"http://127.0.0.1:{server.server_port}/",
                configuration=dict(max_duration_seconds=45, delay_seconds=.1),
            ))
            assert reply.status_code == 201, reply.text
            task = new_task(client, reply.json(), goal, mode="autonomous", memory_enabled=False, max_steps=5)
            await execute(*claim())
        finally:
            server.shutdown()
            thread.join(3)
    base = "/api/agent/tasks/" + task["id"]
    state = client.get(base).json()
    steps = client.get(base + "/steps").json()["items"]
    if case.startswith("aria_"):
        assert "/exhibit" not in visits and "/other" not in visits
        assert state["status"] == "failed" and not state.get("result")
        return
    assert visits.count("/exhibit") == 1, (visits, calls, state.get("error_message"))
    if case == "event":
        assert visits.count("trusted_click") == 1
    if case not in {"plain", "event", "retry", "ready"}:
        assert state["status"] == "failed" and not state.get("result")
        assert calls == ["decide"]
        return
    assert state["status"] == "completed", (calls, state.get("error_message"))
    assert calls == ["decide"] * (2 if case == "retry" else 1)
    assert [step["decision"]["decision"] for step in steps if step["decision"]] == ["CLICK", "COMPLETE"]


@pytest.mark.parametrize(("instruction", "label"), [
    ("Click the trail map and confirm the Pine Valley page loads.", "Trail Map"),
    ("Please click on the Pine Valley link, then verify the Pine Valley landing page opens.", "Pine Valley"),
    ("Click the brochure for Pine Valley. Check that the Pine Valley page is displayed.", "Pine Valley — Brochure"),
])
def test_matching_a_named_destination_does_not_require_a_specific_domain(instruction, label):
    from app.agent.landing import request

    intent = request(instruction, {"mode": "autonomous", "success_criteria": [instruction]})
    assert intent.name == "pine valley"
    link = dict(role="link", tag="a", name=label, actionable=True, href="https://guide.test/trails")
    view = dict(elements=[link], observation_metrics=dict(blocking_modal=False, truncated=False))
    assert intent.link(view) == link
    with pytest.raises(ValueError):
        intent.link(dict(view, elements=[link, dict(link, href="https://guide.test/news")]))


@pytest.mark.parametrize("clause", [
    "Do not click the map and verify the East Lake page opens.",
    "Click the map twice and verify the East Lake page opens.",
    "Click the map and verify the East Lake page opens. Then report its depth.",
    "Click the map and verify the East Lake page opens only after payment.",
    "Click the map if available and verify the East Lake page opens.",
    "Click the map and sign up and verify the East Lake page opens.",
])
def test_compound_contracts_do_not_use_the_simple_page_verifier(clause):
    from app.agent.landing import request

    assert request(clause, {"mode": "autonomous", "success_criteria": [clause]}) is None


@pytest.mark.parametrize("override", [
    {"mode": "supervised"}, {"allow_form_input": True}, {"dataset_id": "records"},
    {"output_format": "csv"}, {"success_criteria": [GOAL, "Report the owner"]},
])
def test_permissions_and_output_contracts_remain_binding(override):
    from app.agent.landing import request

    assert request(GOAL, {"mode": "autonomous", "success_criteria": [GOAL], **override}) is None


@pytest.mark.parametrize("fault", [
    "uncertain", "post_error", "control", "status", "stale_heading", "title", "hidden", "redirect", "same_tab", "modal",
    "blocked", "incomplete_scan", "second_click", "direct", "fallback", "no_dispatch", "edited",
    "rebound", "changed_source", "missing_step", "denied", "claim", "unverified", "side_effect",
])
def test_worker_revalidates_the_original_action_and_next_document(fault):
    from types import SimpleNamespace

    from app.agent import landing
    from app.agent.contracts import Decision

    options = {"mode": "autonomous", "success_criteria": [GOAL]}
    task = SimpleNamespace(objective=GOAL, options=options, job_id="A")
    intent = landing.request(GOAL, options)
    link = dict(role="link", name="Harbor Glass — New Exhibit", href="https://site.test/exhibit",
                tag="a", element_id="el", actionable=True)
    before = dict(elements=[link], url="https://site.test/", tab_id="1", http_status=200,
                  observation_metrics=dict(blocking_modal=False, truncated=False))
    after = dict(url=link["href"], tab_id="1", title="Harbor Glass", http_status=200,
                 headings=["Harbor Glass landing page"], text="Harbor Glass landing page",
                 observation_metrics=dict(blocking_modal=False))
    click = Decision(decision="CLICK", target={"element_id": "el"}, confidence=1,
                     observation="Named exhibit", reason="Visit", expected_result="Open page").model_dump()
    action = dict(phase="action", status="completed", action="CLICK")
    outcome = dict(semantic=dict(name=link["name"], element_id="el"), interaction=dict(changed=True, verified=True),
                   after_url=link["href"], trace=[action], activation=landing.activation(31, click, before, after))
    first = SimpleNamespace(id=31, number=1, approved=None, status="succeeded", decision=click,
                            observation=before, outcome=outcome)
    _, proposed = intent.propose(after, 32)
    last = SimpleNamespace(id=32, number=2, status="succeeded", outcome={}, decision=proposed.model_dump(), observation=after)
    rows = [first, last]
    session = SimpleNamespace(scalars=lambda stmt: rows)
    source, checks = intent.verify(first, last, GOAL)
    result = dict(claims=proposed.model_dump()["claims"], verification=checks.model_dump(),
                  evidence=[dict(source, verification_status="verified")])
    assert landing.current(session, task, result)
    mutations = {
        "uncertain": lambda: outcome.update(uncertain_submission=True),
        "post_error": lambda: rows.append(SimpleNamespace(number=3, status="failed", decision={}, outcome={})),
        "control": lambda: link.update(element_id="other"),
        "status": lambda: after.update(http_status=206),
        "stale_heading": lambda: after["headings"].append("Gone"),
        "title": lambda: after.update(title="Other"),
        "hidden": lambda: after.update(text="Only a menu"),
        "redirect": lambda: after.update(url="https://site.test/other"),
        "same_tab": lambda: after.update(tab_id="2"),
        "modal": lambda: after["observation_metrics"].update(blocking_modal=True),
        "blocked": lambda: link.update(blocked_by_modal=True),
        "incomplete_scan": lambda: before["observation_metrics"].update(truncated=True),
        "second_click": lambda: outcome["trace"].append(action),
        "direct": lambda: outcome.update(navigation_direct=True),
        "fallback": lambda: outcome.update(navigation_recovery=True),
        "no_dispatch": lambda: outcome.pop("activation"),
        "edited": lambda: click.update(reason="Changed"),
        "rebound": lambda: setattr(first, "id", 33),
        "changed_source": lambda: before.update(url="https://site.test/different"),
        "missing_step": lambda: rows.pop(0),
        "denied": lambda: setattr(first, "approved", False),
        "claim": lambda: result["claims"][0].update(text="A different outcome"),
        "unverified": lambda: outcome["interaction"].update(verified=False),
        "side_effect": lambda: outcome["interaction"].update(write_response_status=200),
    }
    mutations[fault]()
    assert not landing.current(session, task, result)


@pytest.mark.parametrize(("body", "blocked"), [
    ("404 Page not found", True),
    ("Service temporarily unavailable", True),
    ("403 Forbidden", True),
    ("Access denied", True),
    ("Sign in to continue", True),
    ("Error 502: Bad gateway", True),
    ("Loading…", True),
    ("Loading, please wait...", True),
    ("Page failed to load. Please try again.", True),
    ("Error 503: Service unavailable. Please try again later.", True),
    ("Learn how to handle loading, please wait messages.", False),
    ("This page is unavailable.", True),
    ("Welcome to Harbor Glass.", False),
    ("Our workshop explains 404 Page not found messages.", False),
    ("403 Forbidden is one of the errors in this guide.", False),
    ("Loading docks open at 9.", False),
])
def test_page_readiness_requires_more_than_http_success(body, blocked):
    from app.agent.landing import request

    intent = request(GOAL, {"mode": "autonomous", "success_criteria": [GOAL]})
    after = dict(url="https://demo.test/exhibit", tab_id="1", title="Harbor Glass", http_status=200,
                 headings=["Harbor Glass landing page"], text=f"Harbor Glass landing page\n{body}",
                 observation_metrics=dict(blocking_modal=False))
    if blocked:
        with pytest.raises(ValueError):
            intent.propose(after, 2)
    else:
        assert intent.propose(after, 2)[0]["quote"] == after["headings"][0]
