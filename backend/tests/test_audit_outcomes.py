"""Scripted decisions and real database boundaries, without live inference."""
from types import SimpleNamespace

import pytest

from app.agent.contracts import Decision, Verification
from app.agent.runner import AgentRunner
from app.cognition.memory import embeddings, integration
from app.config import settings
from app.research.contracts import Mode, Question, route
from test_research_recovery import engine, seed


def test_fact_check_url_preserves_verification_intent():
    prompt = "Verify the battery life reported by https://example.org/battery"
    assert route(Question(question=prompt), [])[1] == Mode.FACT_CHECK
    assert route(Question(question=prompt, mode=Mode.DEEP), [])[1] == Mode.DEEP


def test_fact_check_two_unrelated_single_source_claims_are_partial():
    research = engine()
    seed(research)
    research.mode = Mode.FACT_CHECK
    research.sources["second"] = {"id": "second", "url": "https://other.example.com/",
                                  "independence_group": "example.com"}
    research.evidence["b"] = {"id": "b", "source_id": "second", "kind": "quote",
                             "quote": "A different battery capacity was reported."}
    research.claims = [{"text": row["quote"], "kind": "fact", "evidence": [identifier],
                        "independent_sources": 2} for identifier, row in research.evidence.items()]
    research.audit_final_claims()
    assert research.result_quality == "partial"
    assert [claim["independent_sources"] for claim in research.claims] == [1, 1]
    assert research.metrics["uncorroborated_facts"] == 2


def test_checkpoint_does_not_publish_unsupported_numbers():
    research = engine()
    seed(research)
    research.claims = [{"text": "Battery capacity is 90 kWh.", "kind": "fact", "evidence": ["e"]}]
    research.audit_final_claims()
    assert research.claims == []
    assert research.result_quality == "partial"


@pytest.mark.parametrize("claim", ["The pack lasts 99 hours.", 'The pack is "rated for immersion".'])
async def test_optimistic_browser_verifier_cannot_invent_details(claim):
    runner = object.__new__(AgentRunner)
    runner.objective = "Determine how long this pack lasts"
    runner.memory = {"evidence": [{"id": "a", "quote": "The pack lasts 12 hours.", "url": "https://example.com/"}]}
    runner.snapshot, runner.options, runner.controller = {}, {}, None
    runner.research_mode = True
    runner.research_criteria = lambda: [runner.objective]
    runner.artifact_verification_context = lambda: None
    runner.research_check_supported = lambda *args: True
    runner.verification_evidence = lambda *args: runner.memory["evidence"]

    async def checkpoint(controller):
        pass

    async def optimistic(kind, payload, schema):
        return Verification(complete=True, explanation="Confident",
                            checks=[{"criterion": c, "met": True, "evidence_ids": ["a"]}
                                    for c in payload["success_criteria"]])

    runner.ask_model, runner.checkpoint = optimistic, checkpoint
    decision = Decision(decision="COMPLETE", observation="Battery", reason="Answer", confidence=1,
                        expected_result="Verified", claims=[{"text": claim, "evidence_ids": ["a"]}])
    with pytest.raises(ValueError, match="verification incomplete"):
        await runner.complete(decision)
    assert runner.memory["research_partial"]["claims"][0]["text"] == "The pack lasts 12 hours."
    with pytest.raises(ValueError, match="already failed"):
        await runner.complete(decision)


def test_partial_outcome_retains_stable_facts_without_claiming_completion(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    seen = []
    monkeypatch.setattr(integration, "ingest", lambda session, owner, item, **kw: seen.append(item))
    monkeypatch.setattr(integration, "best_effort", lambda func, *args, **kw: func(*args, **kw))
    job = SimpleNamespace(website_id=None, owner="owner", id="task", job_type="research",
                          status="completed", cancel_requested=False)
    result = {"quality": "partial", "evidence": [{"id": "a"}, {"id": "b", "offer_observation": {"volatile_fields": True}}],
              "claims": [{"kind": "fact", "text": "Stable cell specifications.", "evidence": ["a"]},
                         {"kind": "fact", "text": "Retail price is 90 dollars.", "evidence": ["b"]},
                         {"kind": "fact", "text": "Old claim about availability.", "freshness": "stale", "evidence": ["a"]}]}
    integration.task_outcome(None, job, "Check product availability", result)
    assert seen[0].content.startswith("Partial")
    assert [row.content for row in seen[1:]] == ["Stable cell specifications."]


async def test_repeated_decisions_reuse_only_embedding_and_refresh_rows(monkeypatch):
    cfg = settings()
    for key, value in {"memory_enabled": True, "memory_vector_enabled": True, "memory_embedding_provider": "openai_compatible",
                       "memory_embedding_model": "fixture", "memory_embedding_dimensions": 3}.items():
        monkeypatch.setattr(cfg, key, value)
    calls, reads, cache = [], [], {}

    async def embed(values):
        calls.append(values)
        return [[1., 0., 0.]]

    def context(session, scope, objective, budget, **kwargs):
        reads.append(objective)
        return {"items": [len(reads)]}

    monkeypatch.setattr(embeddings, "embed", embed)
    monkeypatch.setattr(embeddings, "context", context)
    for index in range(3):
        result = await embeddings.recall("owner", "workspace", "Find lithium battery specifications", cache=cache)
        assert result["items"] == [index + 1]
    assert len(calls) == 1
    monkeypatch.setattr(cfg, "memory_embedding_revision", "changed")
    await embeddings.recall("owner", "workspace", "Find lithium battery specifications", cache=cache)
    assert len(calls) == 2


def test_independent_batch_corroboration_survives_deduplication():
    from app.research.synthesis import unique_claims

    research = engine()
    seed(research)
    research.mode = Mode.FACT_CHECK
    research.sources["second"] = {"id": "second", "url": "https://other.example.com/",
                                  "independence_group": "example.com"}
    research.evidence["b"] = {"id": "b", "source_id": "second", "kind": "quote",
                              "quote": "The study confirmed the same battery research finding."}
    claim = research.synthesis_state["accepted"][0]
    research.claims = unique_claims([claim, {**claim, "evidence": ["b"]}, claim])
    research.audit_final_claims()
    assert claim["evidence"] == ["e"]
    assert research.claims == [{**claim, "evidence": ["e", "b"], "independent_sources": 2}]
    assert research.result_quality == "complete"


def test_distinct_units_do_not_share_corroboration():
    from app.research.synthesis import unique_claims

    claims = [{"kind": "fact", "text": f"The rating is 1 {unit}.", "evidence": [unit]}
              for unit in ("MW", "mW")]
    assert unique_claims(claims) == claims


@pytest.mark.parametrize("has_excerpt", [False, True])
def test_recovered_empty_or_excerpt_only_answer_stays_partial(has_excerpt):
    research = engine()
    seed(research)
    research.claims = [{"text": research.evidence["e"]["quote"], "kind": "excerpt",
                        "evidence": ["e"]}] if has_excerpt else []
    research.audit_final_claims()
    assert research.result_quality == "partial"
    assert len(research.claims) == int(has_excerpt)
    assert research.metrics["claims_verified"] == 0


def test_directional_arithmetic_requires_compatible_attributed_operands():
    from app.agent.research import comparison_number_supported
    from app.research.integrity import numerical_support

    quotes = ["Cedar costs 10.25 euros.", "Maple costs 16 euros."]
    assert comparison_number_supported("Maple costs €5.75 more than Cedar.", quotes)
    assert comparison_number_supported("Cedar costs €5.75 less than Maple.", quotes[::-1])
    assert not comparison_number_supported("Maple costs €5.75 less than Cedar.", quotes)
    assert not comparison_number_supported("Cedar costs €10.25 more than Maple.", quotes)
    assert not comparison_number_supported("Birch costs €5.75 more than Cedar.", quotes)
    assert not comparison_number_supported("Maple costs €5.75 more than Cedar.", [quotes[0], "Maple costs $16."])
    assert not comparison_number_supported("Maple costs €5.75.", quotes)
    assert not numerical_support("Power is 1 MW.", ["Power is 1 mW."])


async def test_no_embedding_without_context_capacity(monkeypatch):
    cfg = settings()
    for key, value in {"memory_enabled": True, "memory_vector_enabled": True, "memory_context_tokens": 0,
                       "memory_embedding_provider": "openai_compatible", "memory_embedding_model": "fixture",
                       "memory_embedding_dimensions": 3}.items():
        monkeypatch.setattr(cfg, key, value)
    calls = []

    async def embed(values):
        calls.append(values)
        return [[1., 0., 0.]]

    monkeypatch.setattr(embeddings, "embed", embed)
    result = await embeddings.recall("owner", "workspace", "Find battery cell materials", budget=600)
    assert not calls and not result["items"]


def test_comparison_requires_subjects_and_direction_even_when_delta_is_a_price():
    from app.agent.research import comparison_number_supported

    assert not comparison_number_supported("Birch costs €5 more than Cedar.",
                                           ["Maple costs €15.", "Cedar is €10."])
    assert not comparison_number_supported("Cedar costs €5 more than Maple.", ["Cedar costs €5."])
    assert not comparison_number_supported("Cedar costs €5 more than Maple.",
                                           ["Cedar costs €5.", "Maple costs €10.", "Maple offers free support."])
    assert not comparison_number_supported("Birch costs €5 more than Cedar.",
                                           ["Maple costs €15.", "Cedar is €10."], ["Maple", "Cedar"])
