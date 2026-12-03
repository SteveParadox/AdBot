"""Real local browser + API + worker + deterministic model test double."""
import json
import os
import time
from pathlib import Path

import pytest
from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.responses import JSONResponse

from app.fixture import app as fixture_app
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, agent_servers, new_task, set_url  # noqa: F401
from testsupport.model_fixture import app as model_app

OBJECTIVE = "What AI tools would be good for students to use?"
QUOTE = "Study Harbor helps students organize lecture notes and prepare revision flashcards."


@fixture_app.get("/intelligence/{variant}", response_class=HTMLResponse)
def intelligence_page(variant: str, q: str = ""):
    nav = '<a href="/intelligence/search">Search</a>'
    source = f'<main><h1>AI tools for students</h1><h2>Study Harbor</h2><p>{QUOTE}</p></main>'
    if variant == "source" or q:
        return nav + source
    if variant == "initial":
        return nav + source + '<footer>Copyright and navigation</footer>'
    if variant == "navigation":
        return nav + '<main><a href="/intelligence/source">AI tools for students</a></main>'
    if variant == "dynamic":
        return f'<main id="main"><h1>Study resources</h1></main><script>setTimeout(()=>main.innerHTML={json.dumps(source)},200)</script>'
    return '<form role="search"><input name="q" type="search" aria-label="Search"><button>Search</button></form>'


@model_app.post("/intelligence/v1/chat/completions")
async def intelligence_model(request: Request):
    body = await request.json()
    payload = json.loads(body["messages"][-1]["content"])
    evidence = payload.get("evidence", payload.get("session_memory", {}).get("evidence", []))
    ids = [row["id"] for row in evidence if row["quote"] == QUOTE]
    if payload["purpose"] == "synthesize":
        result = {"claims": [{"text": QUOTE, "evidence_ids": ids[:1]}] if ids else []}
    elif payload["purpose"] == "verify":
        result = {"complete": bool(ids), "explanation": "Fixture checks exact source quote and each criterion.",
                  "checks": [{"criterion": c, "met": bool(ids), "evidence_ids": ids[:1]} for c in payload["success_criteria"]]}
    else:
        result = {"decision": "OBSERVE", "observation": "Fixture requests fresh content", "reason": "Await source",
                  "confidence": 1, "expected_result": "Source passages"}
    text = json.dumps(result)
    # Measured serialized estimates, not fabricated production-provider usage.
    usage = {"prompt_tokens": (len(json.dumps(body).encode()) + 3) // 4,
             "completion_tokens": (len(text.encode()) + 3) // 4}
    return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": usage}


@model_app.post("/intelligence-outage/v1/chat/completions")
async def intelligence_outage():
    return JSONResponse({"error": "fixture outage"}, status_code=503)


@fixture_app.get("/rejected-audio-list", response_class=HTMLResponse)
def rejected_audio_list():
    return '''<main><h1>Audio examples</h1>
    <table><thead><tr><th>Name</th><th>Description</th></tr></thead><tbody>
    <tr><td>Echo</td><td>An audio player demonstration for listening to uploaded recordings.</td></tr>
    <tr><td>Wave</td><td>An audio tutorial explaining how to edit recordings in a browser.</td></tr>
    </tbody></table><a href="/intelligence/source">Audio model releases</a></main>'''


@fixture_app.get("/generic-sections", response_class=HTMLResponse)
def generic_sections():
    return '''<main><h1>Daily news</h1>
    <table><thead><tr><th>Name</th><th>Description</th></tr></thead><tbody>
    <tr><td>Rankings</td><td>Find popular software tools with honest assessments of their limitations.</td></tr>
    <tr><td>Updates</td><td>Browse new model and tool announcements with verified release links.</td></tr>
    </tbody></table><a href="/intelligence/source">Audio model releases</a></main>'''


@pytest.mark.browser
async def test_unrelated_section_cards_yield_to_observed_subject_link(
    client, target, agent_config, agent_servers, monkeypatch,  # noqa: F811
):
    from app.agent.runner import AgentRunner
    async def unexpected_inference(*args, **kwargs):
        raise AssertionError("Observed subject link must precede decision inference")
    monkeypatch.setattr(AgentRunner, "ask_model", unexpected_inference)
    set_url(client, target, "/generic-sections")
    task = new_task(client, target, objective="list audio models", mode="autonomous",
                    max_steps=1, allow_search_input=True, allow_form_input=False)
    await execute(*claim())
    steps = client.get("/api/agent/tasks/" + task["id"] + "/steps").json()["items"]
    assert steps[0]["decision"]["decision"] == "NAVIGATE"
    assert steps[0]["decision"]["url"].endswith("/intelligence/source")
    saved = client.get("/api/agent/tasks/" + task["id"]).json()
    assert saved["model_calls"] == 0
    assert saved["status"] != "completed"


@pytest.mark.browser
async def test_rejected_capture_recovers_through_observed_frontier_without_decision_inference(
    client, target, agent_config, agent_servers, monkeypatch,  # noqa: F811
):
    from app.agent.runner import AgentRunner
    async def reject(self, capture):
        for row in capture["records"].values():
            row["classification"] = "excluded"
    async def unexpected_inference(*args, **kwargs):
        raise AssertionError("Observed recovery must precede another model decision")
    monkeypatch.setattr(AgentRunner, "classify_structured", reject)
    monkeypatch.setattr(AgentRunner, "ask_model", unexpected_inference)
    set_url(client, target, "/rejected-audio-list")
    task = new_task(client, target, objective="list audio models", mode="autonomous",
                    max_steps=3, allow_search_input=True, allow_form_input=False)
    await execute(*claim())
    steps = client.get("/api/agent/tasks/" + task["id"] + "/steps").json()["items"]
    actions = {step["number"]: step for step in steps}
    assert actions[1]["decision"]["decision"] == "CAPTURE_RECORDS"
    assert "no qualifying records" in actions[2]["outcome"]["error"]
    assert actions[3]["decision"]["decision"] == "NAVIGATE"
    assert actions[3]["decision"]["url"].endswith("/intelligence/source")
    saved = client.get("/api/agent/tasks/" + task["id"]).json()
    assert saved["model_calls"] == 0
    assert saved["status"] != "completed"
    assert saved["memory"]["planning"]["replans"]


@pytest.mark.browser
@pytest.mark.parametrize("variant", ["initial", "navigation", "search", "dynamic"])
async def test_evidence_driven_worker_flow(client, target, agent_config, agent_servers, variant):  # noqa: F811
    agent_config.ai_base_url = "http://127.0.0.1:8766/intelligence/v1"
    set_url(client, target, "/intelligence/" + variant)
    task = new_task(client, target, objective=OBJECTIVE, mode="autonomous", allow_search_input=True, allow_form_input=False)
    start = time.monotonic()
    await execute(*claim())
    elapsed = time.monotonic() - start
    saved = client.get("/api/agent/tasks/" + task["id"]).json()
    steps = client.get("/api/agent/tasks/" + task["id"] + "/steps").json()["items"]
    measurement = {"variant": variant, "seconds": round(elapsed, 3), "calls": saved["model_calls"],
                   "tokens": saved["prompt_tokens"] + saved["completion_tokens"], "steps": len(steps),
                   "status": saved["status"], "evidence": len(saved.get("result", {}).get("evidence", [])),
                   "payload_chars": [r.get("request_chars") for r in saved["memory"].get("model_requests", [])]}
    print("EXECUTION_BENCHMARK " + json.dumps(measurement))
    if os.getenv("ADBOT_EXECUTION_BENCHMARK_FILE"):
        with Path(os.environ["ADBOT_EXECUTION_BENCHMARK_FILE"]).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(measurement) + "\n")
    if os.getenv("ADBOT_EXECUTION_BASELINE"):
        return
    assert saved["status"] == "completed", saved.get("error_message")
    assert saved["result"]["claims"][0]["text"] == QUOTE
    assert saved["result"]["verification"]["complete"]
    assert saved["execution"]["verified_evidence_count"] == 1
    assert saved["execution"]["phase"] == "completed"
    for row in saved["result"]["evidence"]:
        step = next(step for step in steps if step["id"] == row["step_id"])
        sources = [step["observation"], step.get("outcome", {}).get("evidence_observation", {})]
        assert any(source.get("url") == row["url"] and any(chunk["quote"] == row["quote"]
                   for chunk in source.get("research_chunks", [])) for source in sources)
    assert saved["model_calls"] <= 3
    assert len(steps) <= 4
    if variant in {"initial", "navigation"}:
        assert not any(s["decision"].get("decision") == "SEARCH" or s["decision"].get("reason", "").startswith("Open the observed search") for s in steps)


@pytest.mark.browser
async def test_provider_outage_preserves_initial_source_before_any_successful_model_call(client, target, agent_config, agent_servers):  # noqa: F811
    agent_config.ai_base_url = "http://127.0.0.1:8766/intelligence-outage/v1"
    set_url(client, target, "/intelligence/initial")
    task = new_task(client, target, objective=OBJECTIVE, mode="autonomous", allow_search_input=True, allow_form_input=False)
    await execute(*claim())
    saved = client.get("/api/agent/tasks/" + task["id"]).json()
    assert saved["status"] == "failed"
    assert saved["result"]["partial"] and not saved["result"]["verification"]["complete"]
    assert saved["result"]["evidence"][0]["quote"] == QUOTE
    assert saved["result"]["source_excerpts"][0]["text"] == QUOTE
    assert saved["result"]["claims"] == []
    assert "informational_evidence" not in saved["memory"]


@pytest.mark.browser
async def test_observation_cache_invalidates_dynamic_content_and_reads_shadow_and_metadata():
    from playwright.async_api import async_playwright
    from app.agent.semantic_observer import Observer
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context()
            page = await context.new_page()
            await page.set_content(f'<title>Student resources</title><nav>Repeated irrelevant navigation</nav><main><p>{QUOTE}</p><div id="host"></div></main>')
            await page.evaluate("""() => {
                host.attachShadow({mode:'open'}).innerHTML='<p>Student resources include accessible lecture transcripts and study notes.</p>';
                const metadata=document.createElement('script'); metadata.type='application/ld+json';
                metadata.textContent=JSON.stringify({description:'Student resources include a searchable reference library for independent study.'});
                document.head.append(metadata);
            }""")
            observer = Observer()
            first = await observer.observe(page, "t1", "Student resources", research=True)
            second = await observer.observe(page, "t1", "Student resources", research=True)
            assert second["observation_metrics"]["evidence_cache_hit"]
            assert second["evidence_delta"]["unchanged"]
            assert any(row["method"] == "json_ld" for row in first["research_chunks"])
            assert any("accessible lecture transcripts" in row["quote"] for row in first["research_chunks"])
            await page.locator("main > p").evaluate("node=>node.textContent='Student resources now include an updated revision calendar and reference index.'")
            third = await observer.observe(page, "t1", "Student resources", research=True)
            assert not third["observation_metrics"]["evidence_cache_hit"]
            assert not third["evidence_delta"]["unchanged"]
            assert any("updated revision calendar" in row["quote"] for row in third["research_chunks"])
            assert all("Repeated irrelevant navigation" not in row["quote"] for row in third["research_chunks"])
            await page.evaluate("host.shadowRoot.querySelector('p').textContent='Student resources now include updated accessible transcripts and study plans.'")
            fourth = await observer.observe(page, "t1", "Student resources", research=True)
            assert not fourth["observation_metrics"]["evidence_cache_hit"]
            assert any("updated accessible transcripts" in row["quote"] for row in fourth["research_chunks"])
        finally:
            await browser.close()
