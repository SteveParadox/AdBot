"""Observed citations enter the existing verifier; revocation wins through handoff."""
from copy import deepcopy

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified
import pytest

from app.agent.runner import AgentRunner
from app.cognition.memory import experience
from app.cognition.memory.service import Scope, forget
from app.cognition.skills import field_validation, registry
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, SkillRevision, Website, transaction
from field_transfer_probe import CASES, SKILLS, attempt, evaluate, post
from test_stage4_field_review import form, lab, query, task_id, training  # noqa: F401


pytestmark = pytest.mark.browser


def approve(client, item):
    return post(client, f"{SKILLS}/{item['id']}/review", **form(item))


async def test_worker_skips_only_selection_with_a_verified_reviewed_scope(client, monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)
    metrics = {row["mode"]: row for row in await evaluate(client, cases=CASES[:1])}
    assert metrics["training"]["candidates"] == 1
    for phase, row in metrics.items():
        assert row["loads"] == row["steps"] == 1
        assert row["admitted"] == len(row["calls"]) <= row["allowance"]
        assert not row["false_success"]
        if phase in ("approved", "approved_limited"):
            assert row["verified"] and row["supported"]
            assert row["calls"] == ["verify"] and row["origins"] == ["reviewed_field_skill"]
        elif phase.endswith("_limited"):
            assert row["terminal"] == "failed" and not row["calls"]
        elif phase == "bad_citation":
            assert not row["verified"] and row["terminal"] == "failed" and row["calls"][0] == "verify"
        else:
            assert row["verified"] and row["calls"] == ["synthesize", "verify"]
    with transaction() as session:
        row = session.scalar(select(SkillRevision))
        assert row.uses == 2 and row.state == "retired"
        episodes = session.scalars(select(MemoryEntry).where(MemoryEntry.category == "episodic")).all()
        borrowed = [e for e in episodes if e.properties.get("strategy") == "reviewed_field_skill"]
        assert len(borrowed) == 2
        assert all(e.properties["lookup_version"] == str(row.version) for e in borrowed)
        assert all(experience._valid(e.properties) for e in borrowed)
        history = experience.summarize(session, Scope(row.owner, row.website_id))
        cohort, = [c for group in history["groups"] for c in group["strategies"]
                   if c["strategy"] == "reviewed_field_skill" and c["worker_verified"]]
        assert cohort["version"] == row.version and cohort["worker_verified"] == 2


async def test_site_and_format_bound_scope_rollback_feedback_and_restore(client, lab):  # noqa: F811
    create, _ = lab
    site, browser, initial = await training(client, lab)
    one = approve(client, initial)
    other = create()
    assert not (await attempt(client, browser, other, CASES[0], "approved_limited"))["verified"]
    assert not query(client, other)
    assert (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    # A field selected by a skill cannot itself teach another version.
    learner = task_id(site)
    assert client.post(SKILLS + "/from-task", json={"job_id": learner}).status_code == 422
    assert len(query(client, site)) == 1
    fallback = await attempt(client, browser, site, CASES[0], "format_change")
    assert fallback["verified"] and fallback["calls"] == ["synthesize", "verify"]
    two = post(client, SKILLS + "/from-task", job_id=task_id(site))
    assert two["state"] == "candidate" and two["skill_id"] == one["skill_id"]
    approve(client, two)
    assert not (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    old = next(entry for entry in query(client, site) if entry["version"] == one["version"])
    assert old["state"] == "superseded"
    path = f"{SKILLS}/{old['id']}/review"
    decision = form(old, "rollback")
    assert client.post(path, json={**decision, "acknowledge_lookup": False}).status_code == 409
    post(client, path, **decision)
    assert (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    with transaction() as session:
        row = session.get(SkillRevision, old["id"])
        session.get(MemoryEntry, row.episode_id).usefulness = -1
    assert not (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    with transaction() as session:
        row = session.get(SkillRevision, old["id"])
        session.get(MemoryEntry, row.episode_id).usefulness = 0
        registry.quarantine_restored(session)
    assert not (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    assert all(item["state"] == "candidate" for item in query(client, site))


@pytest.mark.parametrize("when", ("before", "during"))
async def test_retirement_before_dispatch_or_during_verification_withholds_result(client, lab, monkeypatch, when):  # noqa: F811
    site, browser, initial = await training(client, lab)
    active = approve(client, initial)
    method = "review" if when == "before" else "verify_research"
    original = getattr(AgentRunner, method)
    revoked = []

    async def retire(runner, *args, **kwargs):
        result = await original(runner, *args, **kwargs)
        if not revoked:
            row = post(client, f"{SKILLS}/{active['id']}/review", **form(active, "retire"))
            revoked.append(row["state"])
        return result

    monkeypatch.setattr(AgentRunner, method, retire)
    run = await attempt(client, browser, site, CASES[0], "approved")
    assert revoked == ["retired"] and run["terminal"] == "failed"
    assert run["calls"] == ([] if when == "before" else ["verify"])
    identifier = task_id(site)
    with transaction() as session:
        assert not session.get(AgentTask, identifier).result.get("verification", {}).get("complete")
        assert session.get(SkillRevision, initial["id"]).uses == 0


@pytest.mark.parametrize("change", ("field", "validation", "source", "expires", "destination"))
async def test_ineligible_or_substituted_active_version_cannot_consume_last_call(client, lab, change):  # noqa: F811
    site, browser, initial = await training(client, lab)
    approved = approve(client, initial)
    with transaction() as session:
        row = session.get(SkillRevision, approved["id"])
        if change == "validation":
            manifest = deepcopy(row.manifest)
            manifest["validation"]["panel_digest"] = "6" * 64
            row.manifest = manifest
        elif change == "field":
            row.manifest = {**row.manifest, "fields": ["Other field"]}
        elif change == "source":
            step = session.scalar(select(AgentStep).where(AgentStep.job_id == row.source_job_id))
            step.outcome = {**step.outcome, "decision_origin": "reviewed_field_skill"}
        elif change == "expires":
            session.get(MemoryEntry, row.episode_id).expires_at = 1
        else:
            # Changing the site's own URL exclusions invalidates its source.
            original = session.get(Website, row.website_id)
            original.configuration = {**original.configuration, "excluded_patterns": ["*/local"]}
    if change == "destination":
        with transaction() as session:
            with pytest.raises(ValueError):
                registry._revalidate(session, session.get(SkillRevision, approved["id"]))
    else:
        result = await attempt(client, browser, site, CASES[0], "approved_limited")
        assert result["terminal"] == "failed" and not result["calls"]
    if change in {"field", "validation"}:
        assert not query(client, site)[0]["compatible"]


async def test_validation_is_replayed_once_per_job_never_across_jobs(client, lab, monkeypatch):  # noqa: F811
    site, browser, initial = await training(client, lab)
    approve(client, initial)
    replay = field_validation.evaluate
    panels = []

    def record(*args, **kwargs):
        verdict = replay(*args, **kwargs)
        panels.append(verdict["panel_digest"])
        return verdict

    monkeypatch.setattr(field_validation, "evaluate", record)
    for _ in range(2):
        assert (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    assert panels == [initial["validation"]["panel_digest"]] * 2


@pytest.mark.parametrize("change", ("forget", "feedback", "source", "authority", "destination", "cancel", "attempt"))
async def test_approval_cannot_outlive_its_source_actor_or_delivery(client, lab, monkeypatch, change):  # noqa: F811
    site, browser, initial = await training(client, lab)
    active = approve(client, initial)
    original = AgentRunner.verify_research
    changed = []

    async def mutate(runner, *args, **kwargs):
        result = await original(runner, *args, **kwargs)
        with transaction() as session:
            row = session.get(SkillRevision, active["id"])
            job = session.get(Job, runner.id)
            if change == "forget":
                forget(session, Scope(row.owner, row.website_id), [row.episode_id])
            elif change == "feedback":
                session.get(MemoryEntry, row.episode_id).usefulness = -1
            elif change == "source":
                source = session.get(Job, row.source_job_id)
                source.execution_state = {**source.execution_state, "observed_steps": True}
                # SQLAlchemy otherwise considers equal Python one and true
                # equivalent assignments and leaves the stored JSON untouched.
                flag_modified(source, "execution_state")
                session.flush()
                session.refresh(source)
                assert source.execution_state["observed_steps"] is True
            elif change == "authority":
                runner.memory_owner = "different-principal"
            elif change == "destination":
                site_row = session.get(Website, row.website_id)
                site_row.configuration = {**site_row.configuration, "excluded_patterns": ["*/local"]}
            elif change == "attempt":
                job.execution_state = {**job.execution_state, "lookup_proposed": {}}
            else:
                job.cancel_requested = True
        changed.append(change)
        return result

    monkeypatch.setattr(AgentRunner, "verify_research", mutate)
    metrics = await attempt(client, browser, site, CASES[0], "approved")
    assert changed == [change] and metrics["calls"] == ["verify"]
    assert not metrics["verified"] and metrics["terminal"] == ("cancelled" if change == "cancel" else "failed")
    identifier = task_id(site)
    with transaction() as session:
        assert not session.get(AgentTask, identifier).result.get("verification", {}).get("complete")
        row = session.get(SkillRevision, initial["id"])
        if change == "forget":
            assert row is None
        else:
            assert row.uses == 0
