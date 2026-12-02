import pytest

from app.agent.contracts import Decision, Verification
from app.agent.research import READ_RESEARCH, capture_evidence, ranked_chunks
from app.agent.runner import AgentRunner
from app.agent.routing import select_route


def test_schema_compaction_preserves_real_title_fields():
    from pydantic import BaseModel
    from app.agent.model import response_schema
    class Record(BaseModel):
        title: str
    schema = response_schema(Record)
    assert "title" in schema["properties"] and schema["required"] == ["title"]
    assert "title" not in schema and "title" not in schema["properties"]["title"]


def test_prompt_lookup_routes_to_evidence_collection_without_authorizing_sending():
    assert select_route("give me promptto text my girlfriend", {}).name == "informational"
    assert select_route("give me a template for a meeting invitation", {}).name == "informational"
    assert select_route("give me a prompt then send it", {}).name == "workflow"


def test_prompt_text_can_be_relevant_without_repeating_the_users_relationship_term():
    objective = "give me promptto text my girlfriend"
    quote = "Write a kind good-morning message that sounds natural and includes one personal detail."
    chunks = ranked_chunks([{"heading": "Prompt", "quote": quote}], objective, "Good Morning Text Writer", criteria=[objective])
    store = []
    assert capture_evidence({"url": "https://example.test/prompts/morning-message", "title": "Good Morning Text Writer",
                             "research_chunks": chunks}, store, 1, [], [objective]) == 1
    assert store[0]["quote"] == quote and store[0]["verification_status"] == "candidate"


async def test_comparison_cannot_finish_with_separate_uncoupled_subject_claims():
    from app.agent.planning import initial_plan, specification
    runner = object.__new__(AgentRunner)
    runner.objective = "Compare Cedar and Cypress on warranty"
    runner.options = {"success_criteria": [runner.objective]}
    runner.snapshot = {}
    runner.research_mode, runner.comparison_mode = True, True
    runner.artifact_verification_context = lambda: None
    runner.memory = {"planning": initial_plan(specification(runner.objective, [runner.objective], {}, [])), "evidence": [
        {"id": "a", "url": "https://example.test/a", "quote": "Cedar has a two-year warranty."},
        {"id": "b", "url": "https://example.test/b", "quote": "Cypress has a one-year warranty."},
    ]}
    decision = Decision(decision="COMPLETE", observation="Two sources", reason="Compare", confidence=1, expected_result="Comparison",
                        claims=[{"text": "Cedar offers two years of warranty.", "evidence_ids": ["a"]},
                                {"text": "Cypress offers one year of warranty.", "evidence_ids": ["b"]}])
    with pytest.raises(ValueError, match="comparative claim"):
        await runner.complete(decision)


async def test_copied_recommendation_teaser_still_requires_semantic_claim_and_objective_checks():
    runner = object.__new__(AgentRunner)
    source = {"id": "source", "quote": "Writing tools help researchers organize their work.",
              "url": "https://example.test/", "step_id": 1}
    runner.memory = {"evidence": [source]}
    runner.snapshot, runner.options = {}, {}
    runner.controller = None
    runner.objective = "Recommend writing tools for researchers"
    runner.research_mode, runner.recommendation_mode = True, True
    runner.research_criteria = lambda: [runner.objective]
    runner.artifact_verification_context = lambda: None
    requests = []

    async def ask(kind, payload, schema):
        requests.append(payload)
        return Verification(complete=False, explanation="No concrete options or benefits are supported",
                            checks=[{"criterion": criterion, "met": False} for criterion in payload["success_criteria"]])

    async def checkpoint(controller):
        pass

    runner.ask_model, runner.checkpoint = ask, checkpoint
    decision = Decision(decision="COMPLETE", observation="Introductory content", reason="Answer", confidence=1,
                        expected_result="Verified answer", claims=[{"text": source["quote"], "evidence_ids": ["source"]}])
    with pytest.raises(ValueError, match="verification incomplete"):
        await runner.complete(decision)
    criteria = requests[0]["success_criteria"]
    assert any(criterion.startswith("Claim 1:") for criterion in criteria)
    assert any("concrete named options" in criterion for criterion in criteria)
    assert source.get("verification_status") != "verified"


@pytest.mark.browser
@pytest.mark.parametrize("layout", ["numbered", "list", "cards"])
async def test_ranked_products_survive_repeated_introductions_and_are_all_captured(layout):
    from playwright.async_api import async_playwright
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            intros = "".join(f'<p>Students need writing tools for study, research, and revision, introduction {i}.</p>' for i in range(20))
            # Different exact descriptions prevent content deduplication from
            # obscuring the per-product coverage under test.
            items = "".join(f'<h2>{i}. Product {i}</h2><p>It organizes references and preserves original citations for independent projects.</p>'
                            for i in range(1, 13))
            if layout == "list":
                items = '<ol>' + "".join(f'<li><h3>Product {i}</h3><p>It organizes references and preserves original citations for independent projects.</p></li>' for i in range(1, 13)) + '</ol>'
            elif layout == "cards":
                items = "".join(f'<article><h3>Product {i}</h3><p>It organizes references and preserves original citations for independent projects.</p></article>' for i in range(1, 13))
            await page.set_content('<main><h1>Student writing tools</h1>' + intros + items + '</main>')
            chunks = await page.evaluate(READ_RESEARCH, ["students", "writing", "tools"])
            objective = "Recommend writing tools for students"
            ranked = ranked_chunks(chunks, objective, "Student writing tools", criteria=[objective])
            assert len({row["item_name"] for row in ranked[:12]}) == 12
            store = []
            capture_evidence({"url": "https://example.test/ranking", "title": "Student writing tools", "research_chunks": ranked},
                             store, 1, [], [objective])
            assert len({row["item_name"] for row in store if row.get("item_name")}) == 12
            if layout != "cards":
                assert {row["rank"] for row in store if row.get("ranked_item")} == set(range(1, 13))
            assert all(row["verification_status"] == "candidate" for row in store)
        finally:
            await browser.close()
