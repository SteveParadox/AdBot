"""Offline reproduction tests, no browser, no provider, isolated SQL."""

import time
from copy import deepcopy
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from app.agent.adaptive import observe, inventory, delivery, limits, experience, priority, read_scope
from app.agent.claim_review import completion_digest
from app.agent.planning import evaluate
from app.agent.adaptive.logic import fingerprint
from app.agent.adaptive.requirements import compile_request
from app.cognition.memory import service, embeddings, dispatch
from app.cognition.skills import ordering
from app.security import Policy
from app.db import Job, AgentTask, AgentStep, PageVisit, MemoryEntry, SkillRevision, transaction, Session
from app.config import settings
from test_adaptive_priority import submit
from test_adaptive_experience import GOAL, OTHER_GOAL, SKILLS, review


def observed(address, heading, rows, total=None):
    for row in rows:
        row["offsets"] = observe.field_offsets(row["role"], row["fields"].items(), row["quote"])
    return observe._seal(
        dict(version=1, generation=1, total=total, uncertain=[], truncated=False, heading=heading, pages=[], rows=rows),
        address,
    )


def census(client, target, *, consult=False, n=12, goal=None, reads=None):
    goal = goal or (OTHER_GOAL if consult else GOAL)
    r = submit(client, target, objective=goal, adaptive_experience="consult" if consult else "record", max_steps=n + 4)
    assert r.status_code == 201, r.text
    key = r.json()["id"]
    spec = compile_request(goal, [goal])
    with transaction() as db:
        job, task = db.get(Job, key), db.get(AgentTask, key)
        job.status = "running"
        job.started_at = time.time()
        job.lease_token = "local-test-worker"
        job.lease_until = time.time() + 120
        budget = dict(
            tier="adaptive",
            version=1,
            max_tokens=task.options["max_tokens"],
            max_steps=task.options["max_steps"],
            max_model_calls=3,
            deadline=job.started_at + 99,
        )
        limits.anchor(job, task, budget)
        task.memory = {**task.memory, "adaptive_budget": budget}
        url = job.snapshot["base_url"]
        book = inventory.AttributedDirectory(
            spec,
            url,
            Policy(job.snapshot["allowed_domains"], job.snapshot["configuration"]),
            max_rows=settings().agent_collection_max_rows,
            max_bytes=settings().agent_collection_max_bytes,
        )
        base = url.rsplit("/", 1)[0]
        detail = []
        rows = []
        for i in range(n):
            yes = i % 4 in (2, 3) if i >= 4 else bool(i % 2)
            name = f"New {i}" if consult else f"Old {i}"
            if not consult:
                width = "11 cm" if yes else "18 cm"
                words = "pale umber slim" if yes else "bright orange solid"
                summary = f"This meter has a {words} frame."
                label = "Width"
            else:
                width = "16 cm" if yes else "57 cm"
                words = "grey soft wool" if yes else "bright yellow metal"
                summary = f"This board has a {words} edge."
                label = "Length"
            dest = f"{base}/profile/{i}"
            rows.append(
                dict(
                    name=name,
                    text=summary,
                    quote=f"{name} {summary}",
                    fields={},
                    role="article",
                    truncated=False,
                    links=[dest],
                )
            )
            item = dict(
                name=name,
                text="",
                quote=f"{name} {label} {width}",
                fields={label: width},
                role="profile",
                truncated=False,
                links=[],
            )
            detail.append((dest, observed(dest, name, [item])))
        first = observed(url, "Boards" if consult else "Meters", rows, total=n)
        n_reads = reads if reads is not None else (4 if consult else n)
        for number, (dest, read) in enumerate([(url, first)] + detail[:n_reads], 1):
            visit = PageVisit(
                job_id=key,
                requested_url=dest,
                final_url=dest,
                http_status=200,
                navigation_duration_ms=300,
                content_hash=fingerprint(read),
            )
            db.add(visit)
            db.flush()
            step = AgentStep(job_id=key, number=number, observation={})
            db.add(step)
            db.flush()
            data = dict(
                url=dest,
                visit_id=visit.id,
                evaluator_digest=spec.identity,
                inventory=read,
                captured_at=int(step.created_at),
                http_status=200,
            )
            step.observation = inventory.bind_step(step.id, key, data, visit=visit)
            book.record(step.id, step.observation)
            if number <= n_reads:
                action = book.propose(task.memory)
                assert action.url == detail[number - 1][0]
                step.decision = action.model_dump()
                step.outcome = {"status": "ok"}
                step.status = "succeeded"
                book.issued(action.url)
        task.memory = {**task.memory, "directory": book.state, "reasoning": book.work.summary()}
        job.pages_visited = n_reads + 1
        job.execution_state = {**job.execution_state, "observed_steps": n_reads + 1}
        if consult:
            book._active_read_us = [300000] * n_reads
            scope = priority._context(job, spec.identity)
            direct = dict(mode="direct", reason="small", elapsed_us=0, selections=[], observations=[],
                          consulted_steps=list(range(1, n_reads + 1)))
            job.execution_state = {
                **job.execution_state, "reading_experiment": dict(direct, seal=priority._seal(scope, direct))
            }
            runner = SimpleNamespace(
                id=key,
                token=job.lease_token,
                memory_owner=job.owner,
                memory_namespace=job.website_id,
                snapshot=deepcopy(job.snapshot),
                evaluator=spec,
                options=deepcopy(task.options),
                memory=deepcopy(task.memory),
                deadline=budget["deadline"],
                cfg=deepcopy(job.snapshot["configuration"]),
                mode=task.mode,
            )
            return runner, book, step.id
        result = delivery.assemble(spec, book.state)
        assert result["verification"]["complete"], result["verification"]
        plan = deepcopy(task.memory["planning"])
        evaluate(
            plan, step.observation, result["evidence"], verified=True, source_verified=True, collection_complete=True
        )
        task.memory = {**task.memory, "planning": plan, "completion_digest": completion_digest(result)}
        step.status = "succeeded"
        step.outcome = {"proposal_digest": fingerprint(result)}
        step.decision = delivery._step()
        job.status = "completed"
        job.completed_at = time.time()
        task.result = result
        db.flush()
        verdict = delivery.receipt(job, task, result, publishable=True)
        job.execution_state = {**job.execution_state, "objective_outcome": verdict}
        db.flush()
        ordering.capture(db, job, task)
        db.flush()
        episode = db.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == key))
        skill = db.scalar(select(SkillRevision).where(SkillRevision.source_job_id == key))
        assert episode and skill
        return key, service.Scope(job.owner, job.website_id), episode.id, skill.id


@pytest.fixture
def source(client, target, monkeypatch):
    for name in (
        "adaptive_experience",
        "adaptive_intelligence",
        "adaptive_learning",
        "memory_enabled",
        "agent_memory_enabled",
    ):
        monkeypatch.setattr(settings(), name, True)
    fields = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    fields.update(base_url=target["base_url"] + "copper", authorized=True)
    fields["configuration"] = {
        **target["configuration"],
        "max_pages": 40,
        "max_duration_seconds": 100,
        "screenshots": False,
    }
    assert client.patch("/api/websites/" + target["id"], json=fields).status_code == 200
    return census(client, target)


@pytest.fixture
def approved(source, client):
    data = client.get(SKILLS).json()["items"][0]
    response = review(client, data, acknowledge_ordering=True)
    assert response.status_code == 200, response.text
    return source


def _select(client, target, monkeypatch, cost_us):
    runner, book, sid = census(client, target, consult=True)
    with Session() as db:
        prev = priority.previous(db.get(Job, runner.id), runner)
    # The fixture simulates a 300 ms direct read. Pair it with a controlled
    # consultation time. Actual clocks govern lease, freshness and handoff.
    with monkeypatch.context() as clock:
        ticks = iter([0, cost_us * 1000])
        clock.setattr(experience, "time", SimpleNamespace(time=time.time, perf_counter_ns=ticks.__next__))
        lead, pending = priority._candidate(runner, book, 5, 10, prev)
        assert next(ticks, None) is None
    return runner, book, sid, lead, pending


@pytest.mark.parametrize("cost_us", [299999, 300000, 300001])
def test_slow_consultation_stops_at_direct_cost(approved, client, target, monkeypatch, cost_us):
    _, _, _, lead, pending = _select(client, target, monkeypatch, cost_us)
    decision = pending[-1]["experience"]
    if cost_us < 300000:
        assert lead and decision["reason"] == "selected"
    else:
        assert lead is None and decision["stopped"] and decision["reason"] == "cost"
        assert not decision["trials"]


@pytest.fixture
def chosen(approved, client, target, monkeypatch):
    runner, book, sid, lead, pending = _select(client, target, monkeypatch, 100000)
    assert lead and lead.url.endswith("/6"), pending[-1]
    with transaction() as db:
        job = db.get(Job, runner.id)
        priority.checkpoint(db, job, runner, pending)
        step = db.get(AgentStep, sid)
        step.decision = lead.action().model_dump()
    return runner, book, sid, approved


def test_baseline(chosen):
    runner, book, sid, approved = chosen
    with transaction() as db:
        experience.dispatch(db, db.get(Job, runner.id), runner, db.get(AgentStep, sid))


async def test_no_general_embedding_for_ordering_episode(source, monkeypatch):
    key, scope, eid, skid = source
    with transaction() as db:
        text = db.get(MemoryEntry, eid).content
        assert not service.context(db, scope, text)["items"]
    received = []

    async def spy(texts):
        received.extend(texts)
        return None

    monkeypatch.setattr(settings(), "memory_vector_enabled", True)
    monkeypatch.setattr(settings(), "memory_embedding_provider", "openai_compatible")
    monkeypatch.setattr(settings(), "memory_embedding_model", "test")
    monkeypatch.setattr(embeddings, "embed", spy)
    await embeddings.index_batch()
    assert received == []


def test_prior_study_cannot_be_recalled_as_ordinary_memory(source):
    key, scope, eid, skid = source
    with transaction() as db:
        text = db.get(MemoryEntry, eid).content
        assert [i["content"] for i in dispatch.rebuild(db, scope, [(eid, 1)], query=text)] == []


def preflight(chosen):
    runner, book, sid, approved = chosen
    from app.agent.contracts import Decision

    with transaction() as db:
        step = db.get(AgentStep, sid)
        action = Decision.model_validate(step.decision)
        runner.read_ticket = read_scope.before_dispatch(db, runner, sid, step.observation, action)
    book.issued(action.url)
    return action.url


@pytest.mark.parametrize("number", [1, 2, 3, 4])
def test_require_current_anchor_observations_to_use_advice(chosen, number):
    runner, book, sid, approved = chosen
    url = preflight(chosen)
    with transaction() as db:
        db.scalar(select(AgentStep).where(AgentStep.job_id == runner.id, AgentStep.number == number)).observation = {}
    with pytest.raises(InterruptedError):
        read_scope.check_fetch(runner, url)
    with transaction() as db:
        assert db.get(Job, runner.id).pages_visited == 5


@pytest.mark.parametrize(
    "change",
    ["cancel", "negative", "expired", "source_changed", "source_cancelled", "operator", "retained", "approval_changed"],
)
def test_revoke_before_fetch(chosen, change, monkeypatch):
    runner, book, sid, (key, scope, eid, skid) = chosen
    url = preflight(chosen)
    with transaction() as db:
        if change == "cancel":
            db.get(Job, runner.id).cancel_requested = True
        elif change == "negative":
            db.get(MemoryEntry, eid).usefulness = -1
        elif change == "expired":
            db.get(MemoryEntry, eid).expires_at = time.time() - 1
        elif change == "source_changed":
            db.scalar(select(AgentStep).where(AgentStep.job_id == key, AgentStep.number == 1)).observation = {}
        elif change == "source_cancelled":
            db.get(Job, key).cancel_requested = True
        elif change == "operator":
            monkeypatch.setattr(settings(), "adaptive_experience", False)
        elif change == "retained":
            service.policy(db, scope.owner, lock=True).revision += 1
        elif change == "approval_changed":
            db.get(SkillRevision, skid).revision += 1
    with pytest.raises(InterruptedError):
        read_scope.check_fetch(runner, url)
    with transaction() as db:
        assert db.get(Job, runner.id).pages_visited == 5
        assert db.get(SkillRevision, skid).uses == 1


def test_stale_listing(source, client):
    key, scope, eid, skid = source
    current = client.get("/api/memory/v1/retention").json()
    assert client.put("/api/memory/v1/retention", json=current).status_code == 200
    [listing] = client.get(SKILLS).json()["items"]
    assert not listing["compatible"]
    assert review(client, listing, acknowledge_ordering=True).status_code == 422

@pytest.mark.parametrize("change", ["lost", "missing_decision", "bad_seal"])
def test_recovered_lease_needs_the_complete_consultation_receipt(chosen, change, monkeypatch):
    runner, book, sid, approved = chosen
    runner.ordering_pending = None
    monkeypatch.setattr(experience.ordering, "active", lambda *a, **k: None)
    with transaction() as db:
        job = db.get(Job, runner.id)
        step = db.get(AgentStep, sid)
        step.status = "succeeded"
        state = dict(job.execution_state)
        if change == "lost":
            state.pop("reading_experiment")
        elif change == "missing_decision":
            state["reading_experiment"]["experience"]["trials"] = []
        else:
            state["reading_experiment"]["seal"] = "0" * 64
        job.execution_state = state
        with pytest.raises(InterruptedError):
            experience.dispatch(db, job, runner, step)


def test_an_aligned_direct_lead_cannot_request_unbounded_comparisons(chosen, monkeypatch):
    runner, book, sid, approved = chosen
    with Session() as db:
        scope = priority.previous(db.get(Job, runner.id), runner).scope
    state = dict(mode="direct", reason="small", elapsed_us=1000)
    monkeypatch.setattr(experience.transfer, "rank", lambda *a, **k: [0, 1])
    assert experience.advise(runner, book, scope, state, 5, 10, 1) is None
    assert state["experience"]["reason"] == "cost"
    assert state["experience"]["stopped"]

@pytest.mark.parametrize("steps", [None, [1, 2, 3], [1, 3, 4], [1, 2, 3, 4, 5]])
def test_missing_or_rolled_back_order_limit_is_never_reset(chosen, steps):
    runner, book, sid, _ = chosen
    with Session() as db:
        prev = priority.previous(db.get(Job, runner.id), runner)
    state = dict(prev.ledger, consulted_steps=steps)
    state.pop("seal")
    state["seal"] = priority._seal(prev.scope, state)
    saved = priority.Previous(prev.scope, state if steps else None)
    with pytest.raises(InterruptedError):
        priority._candidate(runner, book, 5, 10, saved)

def test_restore_cannot_erase_a_suspended_ordering_review(approved, client):
    from app.cognition.skills.registry import quarantine_restored
    with transaction() as db:
        row = db.get(SkillRevision, approved[-1])
        row.state = "superseded"
        row.last_action = "adverse_replay"
        db.flush()
        quarantine_restored(db)
    [proposal] = client.get(SKILLS).json()["items"]
    assert proposal["state"] == "candidate"
    assert not proposal["compatible"] and proposal["unavailable_reason"] == "adverse_replay"
    assert review(client, proposal, acknowledge_ordering=True).status_code == 409
