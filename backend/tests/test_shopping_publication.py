"""Final SQL ownership checks apply after the shopping worker has recovered."""

import time

import pytest
from sqlalchemy import select

from app import worker
from app.agent.review_protocol import digest
from app.cognition.memory.integration import task_outcome
from app.config import settings
from app.db import Job, MemoryEntry, transaction
from app.jobs import claim, recover_expired
from app.research.checkpoint import freeze
from app.research.runner import ResearchRunner
from app.research.service import Research
from test_research_publication import snapshot
from test_shopping_verification import add, purchase


@pytest.mark.parametrize("limit,second,expected", [
    ("under €50", "R28", "partial"),
    ("under €50", "R41", "complete"),
    ("below €45.50", "R41", "partial"),
    ("up to €45.50", "R41", "complete"),
])
async def test_lease_recovery_rechecks_distinct_count_and_price_relation(client, monkeypatch, limit, second, expected):
    job_id, token = coordinator(client, monkeypatch, limit, second)
    await worker.execute(job_id, token)
    status, result, events = snapshot(job_id)
    assert status == "completed"
    assert result["quality"] == expected
    assert result["verification"]["complete"] is (expected == "complete")
    assert result["metrics"]["model_calls"] == 0 and result["metrics"]["checkpoint_recoveries"] == 1
    assert events.count("completed") == 1 and "answer_chunk" in events
    with transaction() as session:
        assert "research_checkpoint" not in session.get(Job, job_id).execution_state


def coordinator(client, monkeypatch, limit, second):
    monkeypatch.setattr(settings(), "ai_provider", "disabled")
    monkeypatch.setattr(settings(), "research_enabled", True)
    response = client.post("/api/research/v1/query", json={"question": f"Find two fountains {limit}."})
    assert response.status_code == 202 and response.json()["mode"] == "shopping"
    job_id, token = claim()
    assert job_id == response.json()["id"]
    first = ResearchRunner(job_id, token)
    session = Research(first.owner, first.question, first.mode, first.intent, first.budget,
                       time.monotonic() + 45, [], first.publish, first.gate,
                       context=first.context, conversation=first.conversation)
    session.search_done = session.synthesis_done = True
    add(session, 1)
    add(session, 2, model=second)
    first.record_checkpoint(freeze(session))
    with transaction() as db:
        db.get(Job, job_id).lease_until = 0
    recover_expired()
    resumed, replacement = claim()
    assert resumed == job_id and replacement != token
    return job_id, replacement


@pytest.mark.parametrize("altered", ["price", "label", "receipt", "count", "drop"])
async def test_new_projection_digest_cannot_override_the_offer_evidence(client, monkeypatch, altered):
    job_id, token = coordinator(client, monkeypatch, "under €50", "R28")
    run = ResearchRunner.run
    prepared, learned = [], []

    async def change(self):
        await run(self)
        result = self.result
        prepared.append(result["quality"])
        if altered == "price":
            result["products"][0]["price"] = "1.00"
        elif altered == "label":
            result["products"][0]["within_budget"] = False
        elif altered == "drop":
            result.pop("verification")
        elif altered == "receipt":
            result["verification"]["shopping"]["evidence_ids"] = []
        elif altered == "count":
            result["quality"] = "complete"
            result["verification"].update(complete=True, outcome="verified_complete", missing=[])
        self.result_digest = digest(result)

    monkeypatch.setattr(ResearchRunner, "run", change)
    monkeypatch.setattr("app.cognition.memory.integration.task_outcome", lambda *a, **kw: learned.append(True))
    await worker.execute(job_id, token)
    status, result, events = snapshot(job_id)
    assert prepared == ["partial"]
    assert status == "failed" and not result and not learned
    assert "answer_chunk" not in events and "completed" not in events


async def test_disputed_price_never_becomes_a_learned_fact(client, monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    question = "Find two fountains under €50."
    engine = purchase(question)
    name = "Valley Exposition Art Nouveau fountain"
    disputed = f"The {name} costs €96."
    unaffected = "The Valley fountain offers two decorative finishes."
    add(engine, 1, name=name, claim=disputed)
    add(engine, 2, model="R51", claim=unaffected)
    result = await engine.run()
    assert result["verification"]["outcome"] == "unresolved"
    with transaction() as db:
        job = Job(owner="shopping-test", job_type="research", status="completed", snapshot={})
        db.add(job)
        db.flush()
        task_outcome(db, job, question, result)
        learned = db.scalars(select(MemoryEntry.content).where(
            MemoryEntry.source_job_id == job.id, MemoryEntry.category == "semantic")).all()
        assert learned == [unaffected]
    assert next(c["kind"] for c in result["claims"] if c["text"] == disputed) == "excerpt"
    assert result["evidence_graph"]["conflicts"]
