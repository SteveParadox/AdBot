"""A partially useful first page must not consume the last discovery step in synthesis."""
import pytest

import adaptive_probe
from field_transfer_probe import post
from app.agent.model import ModelClient
from app.jobs import claim
from app.worker import execute


@pytest.mark.browser
@pytest.mark.parametrize("missing", ["Width", "Height"])
@pytest.mark.parametrize("scenario", ["direct", "stalled", "conflict"])
async def test_collects_missing_property_before_synthesis(client, monkeypatch, missing, scenario):
    known = "Width" if missing == "Height" else "Height"
    quotes = {"Height": "Height: 72 metres", "Width": "Width: 114 metres"}
    head = "<title>Silver Dam</title><main><h1>Silver Dam</h1>"
    initial = (head + f"<p>{quotes[known]}</p>"
               f'<a href="/a">Silver Dam {known} Catalogue</a>'
               f'<a href="/b">Silver Dam {missing}</a></main>')
    response = head + f"<p>{quotes[missing]}</p>"
    if scenario == "stalled":
        # A promising archive repeats the known fact. A third source
        # was visible only on the original page.
        initial = initial.replace("</main>", f'<a href="/c">{missing}</a></main>')
        response = head + f"<p>{quotes[known]}</p>"
    if scenario == "conflict":
        response += f"<p>{known}: 87 metres</p>"
    monkeypatch.setattr(adaptive_probe, "pages", lambda _: {
        "/": (200, initial), "/a": (200, head + f"<p>{quotes[known]}</p></main>"),
        "/b": (200, response + "</main>"),
        "/c": (200, head + f"<p>{quotes[missing]}</p></main>"),
    })
    calls = []

    async def model(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "synthesize":
            if "excerpts" in payload:
                return schema(numbers=[row["number"] for row in payload["excerpts"]])
            return schema(claims=[{"text": row["quote"], "evidence_ids": [row["id"]]}
                                  for row in payload["evidence"]])
        if kind == "verify":
            matches = {f"Claim {n}: " + item["text"]: item["evidence_ids"]
                       for n, item in enumerate(payload["claims"], 1)}
            refs = [row["id"] for row in payload["evidence"]]
            return schema(complete=True, explanation="Literal candidates only", checks=[
                {"criterion": rule, "evidence_ids": matches.get(rule, refs), "met": True}
                for rule in payload["success_criteria"]])
        return schema(decision="FAIL", text="No proposed action", observation="Read", confidence=1,
                      reason="No proposal", expected_result="Report incomplete")

    monkeypatch.setattr(ModelClient, "request", model)
    with adaptive_probe.local_site(None) as (host, loads):
        site = post(client, "/api/websites", name="Hydrology", allowed_domains=["127.0.0.1"],
                    base_url=host+"/", authorized=True, configuration={
                        "respect_robots": False, "delay_seconds": .1, "max_duration_seconds": 60,
                        "screenshots": False, "retries": 0, "navigation_timeout_ms": 5000})
        job_id = post(client, "/api/agent/tasks", website_id=site["id"],
                      objective="What is the height and width of Silver Dam?",
                      mode="autonomous", max_steps=3 if scenario == "stalled" else 2, memory_enabled=False, visual_reasoning=False,
                      session_persistence=False, allow_form_input=False, allow_search_input=False,
                      allow_downloads=False)["id"]
        await execute(*claim())
        saved = client.get("/api/agent/tasks/" + job_id).json()
        if scenario == "conflict":
            assert ("GET", "/b") in loads
            assert saved["status"] == "failed" and not saved["result"]["verification"]["complete"]
            assert not saved["result"]["claims"]
            return
        assert saved["status"] == "completed", (saved.get("error_message"), loads, calls)
        if scenario == "stalled":
            assert loads.count(("GET", "/c")) == 1
        assert calls == ["synthesize", "verify"]
        assert ("GET", "/a") not in loads and loads.count(("GET", "/b")) == 1
        assert {row["text"] for row in saved["result"]["claims"]} == set(quotes.values())
        assert saved["result"]["verification"]["complete"]


def test_filled_gap_returns_to_synthesis_without_erasing_the_previous_refusal():
    from app.cognition.strategy import decide_strategy
    spec = {"objective": "Find both quantities", "success_criteria": ["first", "second"]}
    memory = {"planning": {"specification": spec}, "evidence": [{"id": "one", "quote": "first"}],
              "research_coverage": {"criteria": {"first": ["one"]}},
              "failed_completion": {"evidence_ids": ["one"]},
              "verification_feedback": {"problems": ["second"]}}
    args = {"research": True, "maximum": 8, "history_items": 0}
    assert decide_strategy(memory, {}, step=1, **args).method == "alternative_source"
    memory["evidence"].append({"id": "two", "quote": "second"})
    memory["research_coverage"]["criteria"]["second"] = ["two"]
    assert decide_strategy(memory, {}, step=2, **args).method == "synthesize"
    assert memory["verification_feedback"] == {"problems": ["second"]}
    assert decide_strategy(memory, {}, step=3, **args).method == "alternative_source"


async def test_counterevidence_stays_visible_even_when_the_critic_disagrees_with_the_only_citation():
    from app.agent.claim_review import review
    from app.agent.contracts import Claim, Verification
    from app.agent.research import citation_candidates
    from app.agent.runner import AgentRunner

    runner = AgentRunner.__new__(AgentRunner)
    runner.research_mode = True
    runner.objective = "What is the price of Birch?"
    runner.memory = {}
    claim = Claim(text="Birch costs €39.", evidence_ids=["one"])
    criterion = "Claim 1: " + claim.text
    rows = {"one": {"id": "one", "quote": claim.text}, "two": {"id": "two", "quote": "Birch costs €47."}}
    rows.update({str(i): {"id": str(i), "quote": f"Birch price guide, section {i}"} for i in range(16)})
    vote = Verification(complete=True, explanation="Approved", checks=[
        {"criterion": criterion, "met": True, "evidence_ids": ["one"]}])
    assert await review(runner, [claim], vote, {criterion}, rows)
    assert runner.memory["claim_review"]["disputed"] and not vote.checks[0].met
    runner.memory["verification_feedback"] = {"claims": citation_candidates([claim], rows)}
    window = runner.verification_evidence(rows)
    assert len(window) == 12
    assert {item["id"] for item in window[:2]} == {"one", "two"}
    assert not runner.memory.get("research_partial")


@pytest.mark.parametrize("denial", ["none", "unvisited", "excluded", "changed_policy", "modal", "budget", "blocked"])
def test_focus_survives_checkpoint_but_never_grants_authority(denial):
    import json
    from app.agent.discovery import update_frontier
    from app.agent.research_focus import focused_read
    from app.security import Policy

    policy = Policy(["records.test"])
    source, destination = "https://records.test/", "https://records.test/b"
    objective = "What is the depth and area of Green Lake?"
    page = {"url": source, "elements": [
        dict(href=destination, visible=True, ordinary_link=True, role="link", actionable=True,
             name="Green Lake area details"),
        dict(href="https://records.test/c", visible=True, ordinary_link=True, role="link", actionable=True,
             name="Green Lake depth catalogue")]}
    memory = {"planning": {"specification": {"objective": objective, "success_criteria": [objective]}},
              "discovery_frontier": update_frontier({}, page, objective, policy, ()),
              "visited_urls": [source], "evidence": []}
    assert not focused_read(memory, page, policy, ())
    memory = json.loads(json.dumps(memory))
    assert "area details" not in json.dumps(memory)
    memory["evidence"].append({"id": "x", "quote": "Depth: 53 m", "heading": "Green Lake",
                               "source_title": "Green Lake", "extraction_method": "rendered_dom"})
    later = {"url": "https://records.test/other", "elements": []}
    if denial == "unvisited":
        memory["visited_urls"] = []
    if denial == "changed_policy":
        policy = Policy(["other.test"])
    if denial == "modal":
        later["blocking_modal"] = True
    if denial == "budget":
        memory["adaptive_budget"] = {"max_model_calls": 1}
    if denial == "blocked":
        later["http_status"] = 403
    choice = focused_read(memory, later, policy, [destination] if denial == "excluded" else [])
    if denial == "none":
        assert choice and choice.url == destination
    else:
        assert choice is None


def test_joint_subject_and_property_disambiguate_shared_terms():
    from app.agent.discovery import update_frontier
    from app.agent.research_focus import focused_read
    from app.security import Policy

    policy = Policy(["records.test"])
    source = "https://records.test/"
    objective = "What are the width and height of Silver Dam? What are the width and height of Oak Dam?"
    page = {"url": source, "elements": [
        dict(href=source + path, visible=True, ordinary_link=True, role="link", actionable=True, name=name)
        for path, name in [("a", "Silver Dam width"), ("b", "Oak Dam height")]]}
    memory = {"planning": {"specification": {"objective": objective, "success_criteria": [objective]}},
              "discovery_frontier": update_frontier({}, page, objective, policy, ()),
              "visited_urls": [source], "evidence": [
                  {"id": str(i), "quote": prop + ": 15 m", "heading": dam, "source_title": dam,
                   "extraction_method": "rendered_dom"}
                  for i, (prop, dam) in enumerate([("Width", "Silver Dam"), ("Height", "Silver Dam"),
                                                   ("Width", "Oak Dam")])]}
    choice = focused_read(memory, page, policy, ())
    assert choice and choice.url == source + "b"
