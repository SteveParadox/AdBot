"""Observed citations enter the existing verifier; revocation wins through handoff."""
from copy import deepcopy

from playwright.async_api import Route
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified
import pytest

from app.agent.memory import save_memory
from app.agent.runner import AgentRunner
from app.cognition.memory import experience
from app.cognition.memory.service import Scope, forget
from app.cognition.skills import field_validation, registry
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, SkillRevision, Website, transaction
from field_transfer_probe import CASES, SKILLS, Case, attempt, evaluate, post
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
        assert sum(e.properties["outcome"] == "verified" for e in borrowed) == 2
        assert sum(e.properties["outcome"] == "failed" for e in borrowed) == 1
        assert all(e.properties["lookup_version"] == str(row.version) for e in borrowed)
        assert all(experience._valid(e.properties) for e in borrowed)
        history = experience.summarize(session, Scope(row.owner, row.website_id))
        cohort, = [c for group in history["groups"] for c in group["strategies"]
                   if c["strategy"] == "reviewed_field_skill" and c["worker_verified"]]
        assert cohort["version"] == row.version and cohort["worker_verified"] == 2
        assert cohort["failed"] == cohort["verification_failures"] == 1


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
    blocked = next(item for item in query(client, site) if item["id"] == old["id"])
    assert not blocked["compatible"] and blocked["unavailable_reason"] == "negative_source_feedback"
    assert not post(client, SKILLS + "/from-task", job_id=old["source_job_id"])["compatible"]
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


@pytest.mark.parametrize("change", (
    "forget", "feedback", "source", "authority", "destination", "cancel", "attempt", "dispatch",
))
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
            elif change == "dispatch":
                job.execution_state = {**job.execution_state, "lookup_dispatched": "0" * 64}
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


async def test_failed_dispatched_selections_follow_their_version_without_reteaching(client, lab):  # noqa: F811
    site, browser, initial = await training(client, lab)
    active = approve(client, initial)
    assert (await attempt(client, browser, site, CASES[0], "approved"))["verified"]
    for _ in range(2):
        failure = await attempt(client, browser, site, CASES[0], "bad_citation")
        assert failure["calls"] == ["verify"] and failure["terminal"] == "failed"
    with transaction() as session:
        row = session.get(SkillRevision, active["id"])
        assert row.uses == 1
        history = experience.summarize(session, Scope(row.owner, row.website_id))
        cohort, = [c for group in history["groups"] for c in group["strategies"]
                   if c["strategy"] == "reviewed_field_skill"]
        assert cohort["version"] == active["version"] and cohort["tasks"] == 3
        assert cohort["worker_verified"] == 1 and cohort["failed"] == 2
        assert cohort["verification_failures"] == 2 and cohort["review_recommended"]


async def test_adverse_or_substituted_secondary_records_defer_before_dispatch(client, lab, monkeypatch):  # noqa: F811
    site, browser, initial = await training(client, lab)
    active = approve(client, initial)
    original = Route.fulfill
    alternate = ""

    async def substitute(route, *args, **kwargs):
        body = kwargs["body"].replace("Revision group: RB-751", alternate)
        assert alternate in body
        return await original(route, *args, **{**kwargs, "body": body})

    monkeypatch.setattr(Route, "fulfill", substitute)
    for alternate in ("Record validity: erroneous", "Status: withdrawn", "Correction: use IN-214 instead of SZ-082",
                      "Unknown: undocumented", "Revision group: SZ-082", "Other group: RB-751", "Revision group: 72"):
        result = await attempt(client, browser, site, CASES[0], "approved_limited")
        assert result["terminal"] == "failed" and not result["calls"], alternate
    alternate = "Revision group: XV-177"
    assert (await attempt(client, browser, site, CASES[0], "approved_limited"))["verified"]
    with transaction() as session:
        assert session.get(SkillRevision, active["id"]).uses == 1


async def test_replaying_successful_memory_ingestion_counts_one_use_per_task(client, lab):  # noqa: F811
    site, browser, initial = await training(client, lab)
    active = approve(client, initial)
    for expected in (1, 2):
        result = await attempt(client, browser, site, CASES[0], "approved_limited")
        assert result["verified"]
        identifier = task_id(site)
        for _ in range(2):
            with transaction() as session:
                job = session.get(Job, identifier)
                save_memory(session, job, session.get(AgentTask, identifier))
        with transaction() as session:
            entry, = session.scalars(select(MemoryEntry).where(
                MemoryEntry.source_job_id == identifier, MemoryEntry.category == "episodic")).all()
            assert entry.properties["worker_receipt"] == "confirmed"
            assert session.get(SkillRevision, active["id"]).uses == expected
            state = session.get(Job, identifier).execution_state
            assert state["lookup_counted"] == state["lookup_dispatched"]


async def test_calendar_fields_retain_subject_and_attribute_through_learning(client, lab, monkeypatch):  # noqa: F811
    create, browser = lab
    original = Route.fulfill
    sibling = ""

    async def with_companion(route, *args, **kwargs):
        body = kwargs["body"].replace("Previous inspection: 2025-01-01", sibling)
        assert sibling in body
        return await original(route, *args, **{**kwargs, "body": body})

    monkeypatch.setattr(Route, "fulfill", with_companion)
    # Keep the earlier contradictory literal fixture below as a veto. The
    # positive companion must actually predate both events.
    for field, sibling in (("Inspection date", "Volume: 12"), ("Issue date", "Previous issue: 2023-01-01"),
                           ("Calibration date", "Previous inspection: 2025-01-01")):
        site = create()
        pair = Case(field, field, "Oriole Pier", "2024-11-03", "West Shipyard", "2026-11-03", "April 2031")
        assert (await attempt(client, browser, site, pair, "training"))["verified"], field
        candidate, = query(client, site)
        assert candidate["lookup"]["kind"] == "date"
        approve(client, candidate)
        result = await attempt(client, browser, site, pair, "approved_limited")
        assert result["verified"] and result["calls"] == ["verify"], field

    sibling = "Previous issue: 2025-01-01"
    site = create()
    anomalous = Case("Issue date", "Issue date", "Oriole Pier", "2024-11-03", "West Shipyard", "2026-11-03", "April 2031")
    rejected = await attempt(client, browser, site, anomalous, "training")
    assert rejected["terminal"] == "failed" and not query(client, site)

    # The unchanged West Shipyard control can still train a new version.
    assert (await attempt(client, browser, site, anomalous, "candidate"))["verified"]
    source, = query(client, site)
    approve(client, source)
    repeated = await attempt(client, browser, site, anomalous, "training")
    assert repeated["terminal"] == "failed" and "reviewed_field_skill" not in repeated["origins"]


async def test_unambiguous_named_dates_still_face_calendar_review_on_fallback(client, lab):  # noqa: F811
    create, browser = lab
    site = create()
    case = Case("annual", "Inspection date", "East Gate", "2025-06-03",
                "West Gate", "29 February 2024", "March 4, 2025")
    assert (await attempt(client, browser, site, case, "training"))["verified"]
    source, = query(client, site)
    approve(client, source)
    # The companion is Previous inspection: 2025-01-01 in each document.
    for mode in ("memory_off", "approved"):
        result = await attempt(client, browser, site, case, mode)
        assert result["terminal"] == "failed" and "reviewed_field_skill" not in result["origins"]
    clean = await attempt(client, browser, site, case, "format_change")
    assert clean["verified"] and clean["calls"] == ["synthesize", "verify"]
