"""The leased worker must authorize a research answer at publication time."""

import asyncio
from datetime import datetime, timezone
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import worker
from app.agent import publication
from app.config import settings
from app.db import AutomationControl, AutomationEvent, Job, Lease, ResearchConversation, ResearchTask, transaction
from app.jobs import claim, recover_expired
from app.research.checkpoint import freeze
from app.research.publication import observations_current
from app.research.runner import ResearchRunner
from app.research.service import Research
from test_research_objective import OBSERVED, add_source


@pytest.fixture
def start(client, monkeypatch):
    monkeypatch.setattr(settings(), "research_enabled", True)
    monkeypatch.setattr(settings(), "ai_provider", "disabled")

    def enqueue(*, restore=False, fresh_until=None, count="three"):
        request = ({"question": f"Give {count} facts about the Gannet ferry.", "mode": "quick"} if restore
                   else {"question": "Calculate 2 + 2", "mode": "direct"})
        if fresh_until:
            request["freshness"] = "day"
        response = client.post("/api/research/v1/query", json=request)
        assert response.status_code == 202
        key, token = claim()
        assert key == response.json()["id"]
        if restore:
            first = ResearchRunner(key, token)
            engine = Research(first.owner, first.question, first.mode, first.intent, first.budget,
                              time.monotonic() + 45, [], first.publish, first.gate, context=first.context,
                              conversation=first.conversation)
            engine.search_done = engine.synthesis_done = True
            for index, quote in enumerate(OBSERVED[:2]):
                reference = add_source(engine, index, quote)
                if fresh_until:
                    stamp = datetime.fromtimestamp(fresh_until - 86400, timezone.utc).isoformat()
                    row = engine.evidence[reference]
                    row["published_at"] = engine.sources[row["source_id"]]["published_at"] = stamp
                engine.claims.append({"text": quote, "kind": "fact", "evidence": [reference]})
            first.record_checkpoint(freeze(engine))
            with transaction() as session:
                session.get(Job, key).lease_until = 0
            recover_expired()
            resumed, replacement = claim()
            assert resumed == key and replacement != token
            token = replacement
        return key, token

    return enqueue


def snapshot(key):
    with transaction() as session:
        job, task = session.get(Job, key), session.get(ResearchTask, key)
        events = session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == key))
        return job.status, task.result, list(events)


@pytest.mark.parametrize("restore,count,complete", [(False, "", True), (True, "two", True), (True, "three", False)])
async def test_authorized_results_preserve_the_verified_outcome(start, restore, count, complete):
    key, token = start(restore=restore, count=count)
    await worker.execute(key, token)
    status, result, events = snapshot(key)
    assert status == "completed" and events.count("completed") == 1
    assert result["verification"]["complete"] is complete
    assert result["quality"] == ("complete" if complete else "partial")
    assert result["metrics"]["model_calls"] == 0
    assert events.count("answer_chunk") == len(result["answer"].split("\n\n"))
    with transaction() as session:
        assert "research_checkpoint" not in session.get(Job, key).execution_state


@pytest.mark.parametrize("projection", ["product", "claim"])
def test_price_validity_is_checked_for_both_offer_and_claim_projections(projection):
    result = {"claims": [], "products": [], "sources": [], "evidence": []}
    if projection == "product":
        result["products"] = [{"price": "12", "offer_observed_at": 1_735_689_611}]
    else:
        result["evidence"] = [{"id": "observation", "offer_observation": {
            "volatile_fields": True, "observed_at": 1_735_689_611}}]
        result["claims"] = [{"evidence": ["observation"]}]
    runner = SimpleNamespace(result=result, context={"freshness": None})
    assert observations_current(runner, 1_735_689_611 + 120)
    assert not observations_current(runner, 1_735_689_611 + 121)


@pytest.mark.parametrize("change", [
    "disabled", "stop", "research_off", "policy", "owner", "conversation_owner", "question", "mode",
    "intent", "budget", "snapshot", "usage", "runtime_question", "runtime_ownership", "runtime_context",
    "answer", "partial", "claims", "lost_slot",
])
async def test_changed_authority_or_output_prevents_publication_and_memory(start, monkeypatch, change):
    partial = change in {"partial", "claims", "conversation_owner", "intent"}
    key, token = start(restore=partial)
    original = ResearchRunner.run
    prepared, memory = [], []

    async def run(runner):
        await original(runner)
        prepared.append(runner.result["quality"])
        with transaction() as session:
            job, task = session.get(Job, key), session.get(ResearchTask, key)
            if change == "disabled":
                session.merge(AutomationControl(id=1, policy={"disabled": ["research"]}))
            elif change == "stop":
                session.merge(AutomationControl(id=1, policy={"emergency_stop": True}))
            elif change == "research_off":
                monkeypatch.setattr(settings(), "research_enabled", False)
            elif change == "policy":
                monkeypatch.setattr(settings(), "research_browser_enabled", not settings().research_browser_enabled)
            elif change == "owner":
                job.owner = "different"
            elif change == "conversation_owner":
                session.get(ResearchConversation, task.conversation_id).owner = "different"
            elif change == "question":
                task.question = {**task.question, "question": "Calculate 2 + 5"}
            elif change == "mode":
                task.mode = "quick"
            elif change == "intent":
                task.intent = "technical"
            elif change == "budget":
                task.budget = {**task.budget, "seconds": task.budget["seconds"] + 1}
            elif change == "snapshot":
                job.snapshot = {**job.snapshot, "research_context": {}}
            elif change == "usage":
                task.usage = {"model_calls": 1}
            elif change == "runtime_question":
                runner.question.question = "Calculate 3 + 6"
            elif change == "runtime_ownership":
                runner.conversation = "different"
            elif change == "runtime_context":
                runner.context["topic"] = "a different topic"
            elif change == "answer":
                runner.result["answer"] = "The answer is 7."
            elif change == "partial":
                runner.result["quality"] = "complete"
                runner.result["verification"].update(complete=True, outcome="verified_complete")
            elif change == "claims":
                runner.result["claims"][0]["evidence"] = []
            elif change == "lost_slot":
                session.get(Lease, "execution:" + key).expires_at = 0

    monkeypatch.setattr(ResearchRunner, "run", run)
    monkeypatch.setattr("app.cognition.memory.integration.task_outcome", lambda *a, **kw: memory.append(True))
    await worker.execute(key, token)
    assert prepared == ["partial" if partial else "complete"]
    status, result, events = snapshot(key)
    assert not result and not memory and "answer_chunk" not in events and "completed" not in events
    assert status in {"cancelled", "failed"} or change == "lost_slot"


@pytest.mark.parametrize("metric,limit", [
    ("model_calls", "calls"), ("tokens_charged", "tokens"), ("search_requests", "requests"),
    ("pages_attempted", "pages"), ("browser_attempts", "browsers"),
])
async def test_resumed_accounting_must_fit_original_budget(start, metric, limit):
    key, token = start(restore=True)
    with transaction() as session:
        task = session.get(ResearchTask, key)
        task.usage = {metric: task.budget[limit] + 1}
    await worker.execute(key, token)
    status, result, events = snapshot(key)
    assert status == "failed" and not result and "answer_chunk" not in events and "understanding" not in events


async def test_recovered_turn_needs_current_conversation_authority_before_dispatch(start):
    key, token = start(restore=True)
    with transaction() as session:
        task = session.get(ResearchTask, key)
        session.get(ResearchConversation, task.conversation_id).owner = "different"
    await worker.execute(key, token)
    status, result, events = snapshot(key)
    assert status == "failed" and not result and "understanding" not in events


@pytest.mark.parametrize("after", ["resume", "cancel", "disabled", "revoke", "replace"])
async def test_late_pause_holds_recovered_partial_without_redispatch(start, monkeypatch, after):
    key, token = start(restore=True)
    original = ResearchRunner.run
    runs = []

    async def run(runner):
        await original(runner)
        runs.append(runner)
        assert runner.result["metrics"]["checkpoint_recoveries"] == 1
        assert runner.result["quality"] == "partial"
        with transaction() as session:
            session.merge(AutomationControl(id=1, policy={"paused": True}))

    monkeypatch.setattr(ResearchRunner, "run", run)
    task = asyncio.create_task(worker.execute(key, token))
    try:
        async with asyncio.timeout(6):
            while snapshot(key)[0] != "paused":
                assert not task.done()
                await asyncio.sleep(.02)
        assert len(runs) == 1
        assert not snapshot(key)[1] and "answer_chunk" not in snapshot(key)[2]
        await asyncio.wait_for(worker.execute(key, token), 3)
        with transaction() as session:
            session.get(AutomationControl, 1).policy = {"disabled": ["research"]} if after == "disabled" else {}
            if after == "cancel":
                session.get(Job, key).cancel_requested = True
            elif after == "revoke":
                session.get(ResearchTask, key).question = {"question": "A different request."}
            elif after == "replace":
                runs[0].result["claims"] = []
        await asyncio.wait_for(task, 6)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    status, result, events = snapshot(key)
    assert len(runs) == 1
    assert ("answer_chunk" in events) == (after == "resume")
    if after == "resume":
        assert status == "completed" and result["quality"] == "partial"
        assert result["verification"]["missing"] == ["fact_count"]
        assert result["metrics"]["model_calls"] == 0
    else:
        assert status in {"failed", "cancelled"} and not result


@pytest.mark.parametrize("expiry", ["budget", "lease", "citation"])
async def test_expiry_during_final_flush_rolls_back_answer_and_events(start, monkeypatch, expiry):
    fresh_until = time.time() + 5 if expiry == "citation" else None
    key, token = start(restore=bool(fresh_until), fresh_until=fresh_until)
    original = ResearchRunner.persist
    clock = SimpleNamespace(time=time.time)
    monkeypatch.setattr(publication, "time", clock)
    attempted = []

    def persist(runner, session):
        original(runner, session)
        attempted.append(True)
        job = session.get(Job, key)
        limit = fresh_until or (job.lease_until if expiry == "lease" else runner.started + runner.budget.seconds)
        clock.time = lambda: limit + 1

    monkeypatch.setattr(ResearchRunner, "persist", persist)
    await worker.execute(key, token)
    status, result, events = snapshot(key)
    assert attempted == [True] and not result
    assert status == ("running" if expiry == "lease" else "failed")
    assert "answer_chunk" not in events and "completed" not in events


@pytest.mark.parametrize("projection", ["answer", "task_record"])
async def test_storage_cannot_substitute_text_between_authorization_and_streaming(start, monkeypatch, projection):
    key, token = start(restore=True)
    attempted = []

    def record(session, job, objective, result, *args, **kwargs):
        attempted.append(True)
        if projection == "answer":
            result["answer"] = "Changed after verification."
        else:
            session.get(ResearchTask, key).result = {**result, "answer": "Changed before storage."}

    monkeypatch.setattr("app.cognition.memory.integration.task_outcome", record)
    await worker.execute(key, token)
    status, result, events = snapshot(key)
    assert attempted == [True]
    assert status == "failed" and not result and "answer_chunk" not in events and "completed" not in events
