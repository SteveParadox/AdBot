"""Non-browser regression checks for model admission consumers."""
import asyncio

import httpx
import pytest

from app.agent.capabilities import WireProfile
from app.agent.model import ModelClient, warm_local_fallback
from app.agent.model_accounting import AdmissionPaused
from app.browser import Runner
from app.db import ExtractionRun, Job, ResearchTask, transaction
from app.extraction.service import enrich
from app.jobs import claim
from app.research.runner import ResearchRunner
from test_extraction import setup_dataset
from test_provider_handoff import providers  # noqa: F401
from test_provider_reliability import Reply, simulate
from test_research import API, research  # noqa: F401
from test_research_recovery import engine


async def test_canceled_extraction_job_cannot_start_a_model_call(client, target, providers, monkeypatch):  # noqa: F811
    _, dataset = setup_dataset(client, target, {"ai_fallback": True})
    client.post(f"/api/extraction/datasets/{dataset['id']}/run")
    runner = Runner(*claim())
    runner.extraction_source = "https://example.org/catalog"
    with transaction() as session:
        session.get(Job, runner.id).cancel_requested = True
    calls = simulate(monkeypatch)
    options = runner.snapshot["extraction"]
    with pytest.raises(asyncio.CancelledError):
        await enrich(runner, options["definition"], {}, "One observed item.", options["options"])
    assert not calls
    with transaction() as session:
        assert not session.get(ExtractionRun, runner.id).usage.get("tokens")


async def test_research_pause_preserves_reserves_and_cancellation_allows_settlement(client, research):  # noqa: F811
    query = client.post(API + "/query", json={"question": "Calculate 2 + 2", "mode": "direct"}).json()
    runner = ResearchRunner(*claim())
    assert runner.id == query["id"]
    instance = engine(charge=runner.charge)
    with transaction() as session:
        session.get(Job, runner.id).pause_requested = True
    with pytest.raises(AdmissionPaused):
        await instance.account(100, 20, 0, True, {})
    assert instance.token_count == instance.metrics["model_calls"] == 0
    with transaction() as session:
        assert not session.get(ResearchTask, runner.id).usage
        session.get(Job, runner.id).pause_requested = False
    admission = await instance.account(100, 20, 0, True, {})
    with transaction() as session:
        session.get(Job, runner.id).cancel_requested = True
    await instance.account(0, 0, 10, False, admission)
    with transaction() as session:
        assert session.get(ResearchTask, runner.id).usage == {"tokens_charged": 0, "model_calls": 1}
    with pytest.raises(asyncio.CancelledError):
        await runner.charge(model_calls=1, tokens_charged=10)


async def test_native_warmup_and_chat_apply_exact_deployment_context_limit(providers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(providers, "ai_ollama_native", True)
    monkeypatch.setattr(providers, "ai_local_only_purposes", ("route",))
    monkeypatch.setattr(providers, "ai_wire_profiles", {
        f"local:{providers.ai_fallback_model}": WireProfile(context_tokens=2048),
    })
    calls = simulate(monkeypatch, httpx.Response(200, json={"done": True}), httpx.Response(200, json={
        "message": {"role": "assistant", "content": '{"status":"ok"}'},
        "done": True, "prompt_eval_count": 8, "eval_count": 4,
    }))
    assert await warm_local_fallback() is True
    model = ModelClient()
    assert (await model.request("route", {}, Reply, lambda *_: (0, 0))).status == "ok"
    assert [call["options"]["num_ctx"] for call in calls] == [2048, 2048]
