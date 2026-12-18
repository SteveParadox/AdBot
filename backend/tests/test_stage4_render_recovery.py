"""Real worker and owner review boundaries, with loopback and a simulated provider."""
from copy import copy
from dataclasses import replace
import json
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.agent.memory import save_memory
from app.cognition.memory import experience
from app.cognition.memory.service import Scope, forget, policy
from app.cognition.skills import recovery, recovery_registry, recovery_runtime, registry
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, SkillRevision, Website, transaction
from recovery_transfer_probe import SKILLS, attempt, discover, loopback, post, register, review, site_content


pytestmark = pytest.mark.browser
COURSE = dict(signal="Source card", redirect="Source card", busy=False, control="link")
FIRST = dict(subject="Spruce Landing", field="Elevation", value="16 m")
SECOND = dict(subject="Pine Harbor", field="Pier number", value="31")
TARGET = dict(subject="Aspen Ridge", field="Survey date", value="2015-03-02")


def latest(site):
    with transaction() as session:
        return session.scalar(select(Job.id).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()).limit(1))


@pytest_asyncio.fixture
async def trained(client, monkeypatch):
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)
    async with loopback() as web:
        site = register(client, web)
        for record in (FIRST, SECOND):
            result = await attempt(client, web, site, COURSE, record, "teacher")
            assert result["verified"] and result["calls"] == ["decide", "synthesize", "verify"]
            if record == FIRST:
                first = latest(site)
                assert not discover(client, site)
                assert client.post(SKILLS + "/from-task", json={"job_id": first}).status_code == 422
        only, = discover(client, site)
        assert only["recovery"] == {"control": "link", "busy": False}
        assert only["compatible"] and only["state"] == "candidate"
        assert only["source_job_id"] == latest(site) and only["source_job_id"] != first
        with transaction() as session:
            manifest = session.get(SkillRevision, only["id"]).manifest
            for item in (manifest, only):
                assert not any(v in json.dumps(item) for v in (
                    COURSE["signal"], FIRST["subject"], SECOND["subject"], "See details", "/reference", first))
        yield web, site, only, first


def decision(version, action="approve"):
    return {"digest": version["digest"], "revision": version["revision"], "action": action}


async def test_approval_rollback_retirement_and_live_corresponding_peer(client, trained):
    web, site, initial, first = trained
    path = f"{SKILLS}/{initial['id']}/review"
    before = await attempt(client, web, site, COURSE, TARGET, "candidate", limit=2)
    assert not before["verified"] and not before["calls"]
    assert client.post(path, json={**decision(initial), "acknowledge_lookup": True}).status_code == 409
    assert client.post(path, json={**decision(initial), "acknowledge_recovery": 1}).status_code == 422
    active = review(client, initial, "approve")
    other = register(client, web)
    assert not discover(client, other)
    assert not (await attempt(client, web, other, COURSE, TARGET, "approved", limit=2))["verified"]
    with transaction() as session:
        assert registry.discover(session, "unrelated", 0, 10)["items"] == []
    another = post(client, SKILLS + "/from-task", job_id=first)
    assert another["skill_id"] == initial["skill_id"] and another["version"] > active["version"]
    review(client, another, "approve")
    old = next(item for item in discover(client, site) if item["id"] == initial["id"])
    assert old["state"] == "superseded"
    assert client.post(path, json=decision(old, "rollback")).status_code == 409
    rolled = review(client, old, "rollback")
    assert rolled["state"] == "active"
    with transaction() as session:
        registry.quarantine_restored(session)
    candidate = next(item for item in discover(client, site) if item["id"] == initial["id"])
    assert candidate["state"] == "candidate"
    assert client.post(path, json={**decision(rolled), "acknowledge_recovery": True}).status_code == 409
    with transaction() as session:
        row = session.get(SkillRevision, initial["id"])
        peer = session.get(SkillRevision, another["id"])
        forget(session, Scope(row.owner, row.website_id), [peer.episode_id])
    item, = discover(client, site)
    assert not item["compatible"] and item["unavailable_reason"] == "missing_render_example"
    assert client.post(path, json={**decision(candidate), "acknowledge_recovery": True}).status_code == 422
    # Another teacher with a different subject cannot replace the approved proof.
    assert (await attempt(client, web, site, COURSE, TARGET, "candidate"))["verified"]
    assert not discover(client, site)[0]["compatible"]
    assert review(client, item, "retire")["state"] == "retired"


async def test_only_saves_a_decision_never_supplies_a_field_or_skips_review(client, trained):
    web, site, initial, _ = trained
    active = review(client, initial, "approve")
    good = await attempt(client, web, site, COURSE, TARGET, "approved", limit=2)
    assert good["verified"] and good["calls"] == ["synthesize", "verify"]
    assert good["origins"] == [recovery.ORIGIN, "evidence_acquisition"]
    assert good["loads"] == 1 and good["reads"] == 2 and good["unauthorized"] == 0
    learner = latest(site)
    assert client.post(SKILLS + "/from-task", json={"job_id": learner}).status_code == 422
    with transaction() as session:
        job = session.get(Job, learner)
        save_memory(session, job, session.get(AgentTask, learner))
        assert job.execution_state["refresh_dispatched"] == job.execution_state["refresh_counted"]
    for case in ("bad_citation", "stalled"):
        denied = await attempt(client, web, site, COURSE, TARGET, "approved", case=case, limit=2)
        assert denied["origins"][0] == recovery.ORIGIN and denied["origins"].count(recovery.ORIGIN) == 1
        assert not denied["verified"] and not denied["false_success"] and denied["loads"] == 1
    with transaction() as session:
        row = session.get(SkillRevision, active["id"])
        assert row.uses == 1
        history = experience.summarize(session, Scope(row.owner, row.website_id))
        stats, = [item for g in history["groups"] for item in g["strategies"] if item["strategy"] == recovery.ORIGIN]
        assert stats["tasks"] == 3 and stats["worker_verified"] == 1
        assert stats["failed"] == 2 and stats["review_recommended"] and stats["version"] == active["version"]
    disabled = await attempt(client, web, site, COURSE, TARGET, "approved", memory=False, limit=2)
    assert not disabled["calls"] and not disabled["verified"]
    review(client, active, "retire")
    assert not (await attempt(client, web, site, COURSE, TARGET, "retired", limit=2))["verified"]


async def test_changed_link_or_same_cue_drift_preserves_fallback(client, trained):
    web, site, initial, _ = trained
    review(client, initial, "approve")
    # The model has a usable ordinary route. A refresh would consume its only selection step.
    short = await attempt(client, web, site, COURSE, TARGET, "approved", case="redirect", prefer_link=True)
    assert short["verified"] and short["actions"] == ["NAVIGATE", "COMPLETE"]
    full = await attempt(client, web, site, COURSE, TARGET, "approved", case="redirect", step_cap=3, limit=3,
                         prefer_link=True)
    assert full["verified"] and full["actions"] == ["NAVIGATE", "COMPLETE"]
    assert recovery.ORIGIN not in full["origins"] and full["loads"] == 2 and full["unauthorized"] == 0

    def changed(*args):
        pages = site_content(*args)
        pages["/reference"] = pages["/reference"].replace("See details", "Moved record")
        return pages

    with patch("recovery_transfer_probe.site_content", changed):
        for cap in (2, 3):
            result = await attempt(client, web, site, COURSE, TARGET, "approved", case="redirect", step_cap=cap, limit=3)
            assert result["verified"] and result["actions"] == ["NAVIGATE", "COMPLETE"]
            assert recovery.ORIGIN not in result["origins"]


async def test_dispatch_rechecks_current_owner_both_sources_and_checkpoint_in_one_transaction(
        client, trained, monkeypatch):
    web, site, initial, peer_job_id = trained
    active = review(client, initial, "approve")
    original = recovery_runtime.Selection.recheck
    tested = []

    def check(selection, session, job, runner, action, observation):
        args = (session, job, runner, action, observation)
        assert not original(replace(selection, lease=b""), *args)
        unrelated = copy(runner)
        unrelated.memory_owner = "different"
        assert not original(selection, session, job, unrelated, action, observation)
        assert not original(selection, session, job, runner, action.model_copy(update={"decision": "CLICK"}), observation)
        assert not original(selection, session, job, runner, action, {**observation, "feedback": []})
        for condition in ("pause", "control", "step", "answer", "approval", "spent", "calls", "prior", "budget", "off",
                          "consumed", "marker", "site", "origin", "peer", "peer_step", "source", "source_step", "receipt",
                          "counter", "validation", "rollback", "retire"):
            with session.begin_nested() as savepoint:
                version = session.get(SkillRevision, active["id"])
                task = session.get(AgentTask, job.id)
                step = session.get(AgentStep, selection.step_id)
                if condition == "pause":
                    job.pause_requested = True
                elif condition == "control":
                    policy(session, job.owner, lock=True).enabled = False
                elif condition == "step":
                    step.status = "executing"
                elif condition == "answer":
                    step.user_answer = "alternative"
                elif condition == "approval":
                    step.approved = False
                elif condition == "spent":
                    task.prompt_tokens = -1
                elif condition == "calls":
                    task.model_calls = 1
                elif condition == "prior":
                    task.memory = {**task.memory, "recent_actions": [{"action": "OBSERVE"}]}
                elif condition == "budget":
                    task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "max_steps": 1}}
                elif condition == "off":
                    task.options = {**task.options, "memory_enabled": False}
                elif condition == "consumed":
                    job.execution_state = {**job.execution_state, "refresh_dispatched": "0" * 64}
                elif condition == "marker":
                    job.execution_state = {**job.execution_state, "refresh_proposed": {}}
                elif condition == "site":
                    host = session.get(Website, job.website_id)
                    host.configuration = {**host.configuration, "excluded_patterns": ["*/reference"]}
                elif condition == "origin":
                    session.get(Job, peer_job_id).owner = "other-workspace"
                elif condition == "peer":
                    entry = session.scalar(select(MemoryEntry).where(
                        MemoryEntry.source_job_id == peer_job_id, MemoryEntry.category == "episodic"))
                    entry.usefulness = -1
                elif condition in {"peer_step", "source_step"}:
                    teacher = peer_job_id if condition == "peer_step" else version.source_job_id
                    session.scalar(select(AgentStep).where(AgentStep.job_id == teacher, AgentStep.number == 1)).approved = False
                elif condition == "source":
                    session.get(MemoryEntry, version.episode_id).expires_at = 0
                elif condition == "receipt":
                    episode = session.get(MemoryEntry, version.episode_id)
                    episode.properties = {**episode.properties, "strategy": recovery.ORIGIN}
                elif condition == "counter":
                    first = session.get(AgentTask, peer_job_id)
                    first.memory = {**first.memory, "model_requests": [
                        {"purpose": purpose} for purpose in ("decide", "synthesize", "verify")]}
                elif condition == "validation":
                    version.manifest = {**version.manifest, "failed_fixtures": False}
                elif condition == "rollback":
                    version.revision += 1
                elif condition == "retire":
                    version.state = "retired"
                session.flush()
                assert not original(selection, *args), condition
                savepoint.rollback()
            tested.append(condition)
        assert original(selection, *args)
        assert not original(selection, *args)
        return True

    monkeypatch.setattr(recovery_runtime.Selection, "recheck", check)
    result = await attempt(client, web, site, COURSE, TARGET, "approved", limit=2)
    assert len(tested) == 23 and result["verified"] and result["origins"][0] == recovery.ORIGIN
    with transaction() as session:
        job = session.get(Job, latest(site))
        step = session.scalar(select(AgentStep).where(AgentStep.job_id == job.id, AgentStep.number == 1))
        with session.begin_nested() as savepoint:
            step.status, step.outcome = "interrupted", {}
            session.flush()
            attempted = experience._actions(session, job)
            assert attempted["strategy"] == recovery.ORIGIN and attempted["refresh_version"] == str(active["version"])
            job.execution_state = {**job.execution_state, "refresh_dispatched": "0" * 64}
            assert experience._actions(session, job)["strategy"] == "default"
            savepoint.rollback()



async def test_tight_multihop_route_takes_priority_over_an_unchanged_history(client, monkeypatch):
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)

    inferred = False

    def nested(cohort, record, case):
        pages = site_content(cohort, record, case)
        start = pages["/reference"]
        pages["/reference"] = start.replace("/reference/detail", "/reference/index")
        pages["/reference/index"] = start.replace(cohort["signal"], "Index") if case == "redirect" else "Help"
        if inferred:
            pages["/reference/index"] = pages["/reference/index"].replace(
                "See details", record["subject"] + " " + record["field"].lower())
        return pages

    async with loopback() as web:
        site = register(client, web)
        with patch("recovery_transfer_probe.site_content", nested):
            for record in (FIRST, SECOND):
                assert (await attempt(client, web, site, COURSE, record, "teacher"))["verified"]
            review(client, discover(client, site)[0], "approve")
            for cap, calls, inferred in ((3, 12, False), (4, 4, False), (3, 3, True)):
                row = await attempt(client, web, site, COURSE, TARGET, "approved", case="redirect",
                                    step_cap=cap, limit=calls, prefer_link=True)
                assert row["verified"] and row["actions"][-3:] == ["NAVIGATE", "NAVIGATE", "COMPLETE"]
                assert row["steps"] == 3 and row["loads"] == 3 and row["unauthorized"] == 0
                assert recovery.ORIGIN not in row["origins"]
                assert row["calls"].count("decide") == (1 if inferred else 2)


async def test_replay_checks_both_worker_ledgers_and_learning_counters(client, trained, monkeypatch):
    web, site, candidate, peer_id = trained
    monkeypatch.setattr(recovery_registry, "PEER_LIMIT", 1)
    # A more recent task can displace the teacher from bounded discovery,
    # but cannot displace it from the immutable approval proof.
    assert (await attempt(client, web, site, COURSE, TARGET, "candidate"))["verified"]
    assert discover(client, site)[0]["compatible"]
    with transaction() as session:
        version = session.get(SkillRevision, candidate["id"])
        for identifier in (version.source_job_id, peer_id):
            job = session.get(Job, identifier)
            task = session.get(AgentTask, identifier)
            episode = session.scalar(select(MemoryEntry).where(
                MemoryEntry.source_job_id == identifier, MemoryEntry.category == "episodic"))
            for change in ("calls", "steps", "tokens", "empty", "unfinished", "before", "metadata", "usage",
                           "input_tokens", "failure", "retries"):
                with session.begin_nested() as savepoint:
                    if change in ("calls", "steps", "tokens", "empty"):
                        budget = dict(task.memory["adaptive_budget"])
                        if change == "empty":
                            budget.clear()
                        else:
                            key = {"calls": "max_model_calls", "steps": "max_steps", "tokens": "max_tokens"}[change]
                            budget[key] = 1
                        task.memory = {**task.memory, "adaptive_budget": budget}
                    elif change == "unfinished":
                        job.completed_at = None
                    elif change == "before":
                        job.completed_at = job.started_at - 1
                    elif change == "metadata":
                        calls = [{**r, "model": "other-model"} for r in task.memory["model_requests"]]
                        task.memory = {**task.memory, "model_requests": calls}
                    elif change == "usage":
                        task.memory = {**task.memory, "model_usage": {}}
                    else:
                        value = {"failure": "verification", "input_tokens": "-1", "retries": "23"}[change]
                        episode.properties = {**episode.properties, change: value}
                    session.flush()
                    with pytest.raises(ValueError):
                        registry._revalidate(session, version)
                    savepoint.rollback()
        assert registry._revalidate(session, version).pattern.control == "link"


async def test_actual_token_denial_can_recover_without_charging_a_failed_decision(client, trained):
    web, site, initial, _ = trained
    limited = await attempt(client, web, site, COURSE, TARGET, "candidate", tokens=2000)
    assert limited["denials"] == ["decide"] and not limited["calls"] and not limited["verified"]
    review(client, initial, "approve")
    rescued = await attempt(client, web, site, COURSE, TARGET, "approved", tokens=2000)
    assert rescued["verified"] and rescued["calls"] == ["synthesize", "verify"] and rescued["trigger"] == "tokens"
    assert rescued["denials"] == ["decide"] and rescued["admitted"] == 2
    assert rescued["input_estimate"] + rescued["output_estimate"] <= 2000
    ample = await attempt(client, web, site, COURSE, TARGET, "approved", tokens=12000, step_cap=20)
    assert ample["verified"] and ample["calls"] == ["decide", "synthesize", "verify"]
    assert not ample["denials"] and not ample["trigger"]
