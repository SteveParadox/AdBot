"""Observed citations enter the existing verifier; revocation wins through handoff."""
from copy import deepcopy

from sqlalchemy import select
import pytest

from app.agent.runner import AgentRunner
from app.cognition.skills import registry
from app.db import AgentStep, AgentTask, MemoryEntry, SkillRevision, Website, transaction
from field_transfer_probe import CASES, SKILLS, attempt, evaluate, post
from test_stage4_field_review import form, lab, query, task_id, training  # noqa: F401


pytestmark = pytest.mark.browser


def approve(client, item):
    return post(client, f"{SKILLS}/{item['id']}/review", **form(item))


async def test_worker_skips_only_selection_with_a_verified_reviewed_scope(client):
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
