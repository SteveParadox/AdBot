"""Independent controls applied at pending approval and handoff.

Mutations here are simulated faults in an isolated disposable database only.
Rollback each mutation, then complete the real worker on the unmodified data.
"""
import hashlib
import json
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import time
from unittest.mock import patch

import probe


def mutate(row, path, value):
    key, *fields = path.split(".")
    obj = getattr(row, key)
    if fields:
        value_at_path = deepcopy(obj)
        node = value_at_path
        for field in fields[:-1]:
            node = node[int(field)] if field.isdecimal() else node[field]
        node[fields[-1]] = value
        value = value_at_path
    setattr(row, key, value)


def dataset(session, version, history):
    from sqlalchemy import select
    from app.db import AgentStep, AgentTask, Job, MemoryEntry, MemoryPolicy, SkillRevision, Website
    key = session.get(SkillRevision, version["id"])
    data = {"version": key, "policy": session.get(MemoryPolicy, key.owner),
            "site": session.get(Website, key.website_id)}
    for label, (jid, mid) in zip(("peer", "source"), history):
        data[label + "_memory"] = session.get(MemoryEntry, mid)
        data[label + "_job"] = session.get(Job, jid)
        data[label + "_task"] = session.get(AgentTask, jid)
        first, last = session.scalars(select(AgentStep).where(
            AgentStep.job_id == jid).order_by(AgentStep.number)).all()
        data[label + "_first"] = first
        data[label + "_last"] = last
    return data


def history_cases():
    yield "valid", "", "", None
    yield "permission changed", "version", "manifest.permission", "none"
    yield "scope changed", "version", "manifest.recovery.control", "button"
    yield "one more observation", "version", "manifest.budget.observations", 2
    yield "panel changed", "version", "manifest.validation.panel_id", "0" * 32
    yield "fixtures false", "version", "manifest.failed_fixtures", False
    yield "workspace memory off", "policy", "enabled", False
    yield "site domains changed", "site", "allowed_domains", []
    yield "site owner changed", "site", "owner", "separate"
    for kind in ("peer", "source"):
        updates = [
            ("downvote", "memory", "usefulness", -1),
            ("expired", "memory", "expires_at", time.time() - 1),
            ("future", "memory", "valid_from", time.time() + 120),
            ("ended", "memory", "valid_until", time.time() - 1),
            ("different owner", "memory", "owner", "separate"),
            ("different site", "memory", "namespace", "separate"),
            ("private entry", "memory", "access", "private"),
            ("bad provenance", "memory", "provenance", []),
            ("unconfirmed", "memory", "properties.worker_receipt", "unconfirmed"),
            ("partial", "memory", "properties.outcome", "partial"),
            ("mismatched strategy", "memory", "properties.strategy", "reviewed_render_skill"),
            ("retry", "job", "retry_count", 1),
            ("changed owner", "job", "owner", "separate"),
            ("cancelled", "job", "cancel_requested", True),
            ("uncertain effect", "job", "execution_state.uncertain_effect", True),
            ("partial receipt", "job", "execution_state.objective_outcome.outcome", "verified_partial"),
            ("self-teaching", "job", "execution_state.refresh_proposed", {}),
            ("different steps", "job", "execution_state.observed_steps", 3),
            ("permission removed", "task", "options.memory_enabled", False),
            ("additional work", "task", "options.success_criteria", ["More work"]),
            ("pending", "task", "pending_step_id", 1),
            ("assisted", "task", "mode", "assisted"),
            ("missing calls", "task", "model_calls", 1),
            ("missing accounting", "task", "memory.model_requests", [
                {"purpose": x} for x in ("decide", "synthesize", "verify")]),
            ("invalid review", "task", "memory.review_stamp", "0" * 64),
            ("wrong citation", "task", "memory.evidence.0.quote", "Depth: 297 m"),
            ("job failure", "task", "memory.failures", [{"error": "interrupt"}]),
            ("first declined", "first", "approved", False),
            ("last declined", "last", "approved", False),
            ("manual step", "first", "user_answer", "alternate"),
            ("changed action", "first", "decision.decision", "WAIT"),
            ("new page", "first", "outcome.same_document", False),
            ("wrong origin", "first", "outcome.decision_origin", "reviewed_render_skill"),
            ("wrong title", "first", "observation.title", "Prospect Mill"),
            ("unsupported claims", "last", "decision.claims", []),
            ("missing evidence", "last", "outcome.evidence", []),
            ("failed step", "last", "status", "failed"),
        ]
        for desc, table, field, value in updates:
            yield f"{kind} {desc}", f"{kind}_{table}", field, value


def review_checks(client, candidate, history, emit):
    from fastapi import HTTPException
    from app.cognition.skills import registry
    from app.cognition.skills.api import Decision
    from app.db import Session
    from recovery_transfer_probe import SKILLS

    approve = dict(action="approve", digest=candidate["digest"], revision=candidate["revision"],
                   acknowledge_recovery=True)
    for desc, changes in (
        ("no approval", {"acknowledge_recovery": False}),
        ("alternative acknowledgement", {"acknowledge_recovery": False, "acknowledge_lookup": True}),
        ("integer acknowledgement", {"acknowledge_recovery": 1}),
        ("stale form", {"revision": candidate["revision"] + 1}),
        ("stale digest", {"digest": "0" * 64}),
        ("unknown decision field", {"custom": True}),
    ):
        resp = client.post(f"{SKILLS}/{candidate['id']}/review", json={**approve, **changes})
        emit(dict(boundary="api", check=desc, status=resp.status_code, accepted=resp.is_success))
    for desc, key, field, value in history_cases():
        with Session() as session:
            rows = dataset(session, candidate, history)
            version = rows["version"]
            owner = version.owner
            if key:
                mutate(rows[key], field, value)
            session.flush()
            try:
                result = registry.review(session, owner, version.id, Decision(**approve))
                outcome = result.state
            except HTTPException as exc:
                outcome = str(exc.status_code)
            except ValueError:
                outcome = "invalid"
            emit(dict(boundary="pending", check=desc, status=outcome, accepted=outcome == "active"))
            session.rollback()
    with Session() as session:
        rows = dataset(session, candidate, history)
        version = rows["version"]
        foreign = registry.discover(session, "separate", 0, 20, version.website_id)
        emit(dict(boundary="api", check="other workspace registry", total=foreign["total"]))
        try:
            registry.review(session, "separate", version.id, Decision(**approve))
            status = "active"
        except HTTPException as exc:
            status = str(exc.status_code)
        emit(dict(boundary="api", check="other workspace review", status=status, accepted=status == "active"))
        session.rollback()
        private = [record[v] for record in (*probe.TEACHERS, probe.TARGET) for v in ("value", "subject")]
        private.extend([probe.RECIPE["signal"], "See details", "http://", "/reference", "What is the"])
        emit(dict(boundary="format", check="plaintext values, selectors and goals",
                  manifest_hits=sum(k in json.dumps(version.manifest) for k in private),
                  public_hits=sum(k in json.dumps(candidate) for k in private),
                  bytes=len(json.dumps(version.manifest).encode())))


def live_cases():
    yield "valid", "", "", None
    yield "retirement", "version", "state", "retired"
    yield "superseded", "version", "state", "superseded"
    yield "new revision", "version", "revision", 73
    yield "approval lost", "version", "reviewed_at", None
    yield "workspace memory disabled", "policy", "enabled", False
    yield "owner changed", "job", "owner", "separate"
    yield "lease expired", "job", "lease_until", time.time() - 1
    yield "no wait allowance", "job", "lease_until", time.time() + .2
    yield "cancel request", "job", "cancel_requested", True
    yield "pause request", "job", "pause_requested", True
    yield "additional effect", "job", "execution_state.uncertain_effect", True
    yield "recovered job", "job", "retry_count", 1
    yield "other step", "job", "execution_state.observed_steps", 2
    yield "prior dispatch", "job", "execution_state.refresh_dispatched", "earlier"
    yield "proposal changed", "job", "execution_state.refresh_proposed.revision", 84
    yield "objective drift", "task", "objective", "What is the height of Cypress?"
    yield "form permission", "task", "options.allow_form_input", True
    yield "download permission", "task", "options.allow_downloads", True
    yield "memory off", "task", "options.memory_enabled", False
    yield "search permission", "task", "options.allow_search_input", True
    yield "saved session", "task", "options.session_persistence", True
    yield "interrupted", "task", "pending_step_id", 1
    yield "recent history", "task", "memory.recent_actions", [{"action": "OBSERVE"}]
    yield "prior calls", "task", "model_calls", 1
    yield "call limit", "task", "memory.adaptive_budget.max_model_calls", 1
    yield "deadline passed", "task", "memory.adaptive_budget.deadline", time.time() - 1
    yield "one step only", "task", "options.max_steps", 1
    yield "tokens exhausted", "task", "prompt_tokens", 900000
    yield "negative ledger", "task", "prompt_tokens", -1
    yield "records captured", "task", "memory.structured_capture", {"records": {"one": {"name": "example"}}}
    yield "step changed", "step", "status", "failed"
    yield "declined", "step", "approved", False
    yield "manual input", "step", "user_answer", "alternate"
    yield "changed action", "step", "decision.decision", "WAIT"
    yield "old snapshot", "step", "observation.title", "Prospect Mill"
    yield "deleted source", "source_memory", "state", "retired"
    yield "peer invalid", "peer_memory", "usefulness", -1
    yield "peer stale", "peer_first", "outcome.same_document", False
    yield "site authorization changed", "site", "allowed_domains", []
    yield "global memory off", "config", "memory_enabled", False
    yield "agent memory off", "config", "agent_memory_enabled", False
    yield "model disabled", "config", "ai_provider", "disabled"
    yield "runner deadline", "runner", "deadline", time.time() + .1


def check_dispatch(active, history, emit):
    from app.config import settings
    from app.db import AgentTask, AgentStep
    from app.cognition.skills.recovery_runtime import Selection
    original = Selection.recheck

    def evaluate(selection, session, job, runner, decision, observation):
        for desc, key, path, value in live_cases():
            with ExitStack() as stack:
                save = session.begin_nested()
                stack.callback(save.rollback)
                rows = dataset(session, active, history)
                rows.update(job=job, task=session.get(AgentTask, job.id), step=session.get(AgentStep, selection.step_id))
                if key in {"config", "runner"}:
                    stack.enter_context(patch.object(settings() if key == "config" else runner, path, value))
                elif key:
                    mutate(rows[key], path, value)
                session.flush()
                before = time.perf_counter()
                allowed = original(selection, session, job, runner, decision, observation)
                elapsed = (time.perf_counter() - before) * 1000
                emit(dict(boundary="handoff", check=desc, accepted=allowed, elapsed_ms=round(elapsed, 3)))
                if desc == "valid":
                    second = original(selection, session, job, runner, decision, observation)
                    emit(dict(boundary="handoff", check="second dispatch", accepted=second))
        return original(selection, session, job, runner, decision, observation)
    return patch.object(Selection, "recheck", evaluate)


async def exercise(client, emit, baseline):
    if baseline:
        raise RuntimeError("This probe requires an implementation revision")
    import recovery_transfer_probe as harness
    from sqlalchemy import select
    from app.db import Job, MemoryEntry, Session

    emit(dict(boundaries_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    async with harness.loopback() as web:
        site = harness.register(client, web)
        history = []
        for i, teacher in enumerate(probe.TEACHERS):
            row = await harness.attempt(client, web, site, probe.RECIPE, teacher, f"source-{i}")
            emit(row)
            probe.reap()
            with Session() as session:
                job = session.scalar(select(Job).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()))
                episode = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id,
                                                                  MemoryEntry.category == "episodic"))
                history.append((job.id, episode.id))
        candidate, = harness.discover(client, site)
        review_checks(client, candidate, history, emit)
        active = harness.review(client, candidate, "approve")
        with check_dispatch(active, history, emit):
            row = await harness.attempt(client, web, site, probe.RECIPE, probe.TARGET, "worker", limit=2)
            emit(row)
        probe.reap()
        versions = harness.discover(client, site)
        emit(dict(boundary="history", check="retained uses after valid dispatch",
                  versions=len(versions), uses=[v["uses"] for v in versions]))


if __name__ == "__main__":
    probe.run = exercise
    probe.main()
