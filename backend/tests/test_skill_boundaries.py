"""Promotion and reuse must fail closed on stale provenance or ambiguous mappings."""
import pytest

from app.agent.structure import summarize_structure
from app.cognition.skills import runtime, table_mapping
from app.config import settings
from app.db import AgentTask, Job, MemoryEntry, SkillRevision, transaction
from test_stage4_skill_mapping import GOAL, active, current, page


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)


@pytest.mark.parametrize("fault", ["different_task", "different_lease", "flag_cleared", "new_answer", "source_uncertain",
                                   "source_no_longer_verified", "source_scope", "source_flags", "source_opt_in", "target_uncertain",
                                   "rejected_source", "rejected_scope", "exhausted_budget"])
def test_recheck_requires_the_current_request_and_the_original_source(client, target, fault):
    site = target["id"]
    row = active(client, site)
    job_id = current(site)
    observation, groups = page()
    proposal = runtime.propose(job_id, "active", GOAL, {}, observation, groups)
    assert proposal
    if fault == "different_task":
        job_id = current(site)
    with transaction() as session:
        job = session.get(Job, job_id)
        source = session.get(Job, row["source_job_id"])
        episode = session.get(MemoryEntry, session.get(SkillRevision, row["id"]).episode_id)
        if fault == "different_lease":
            job.lease_token = "next"
        if fault == "flag_cleared":
            job.execution_state = {}
        if fault == "new_answer":
            session.get(AgentTask, job_id).memory = {"answers": ["use a different column"]}
        if fault == "rejected_source":
            session.get(AgentTask, job_id).memory = {"rejected_collection_sources": [observation["url"]]}
        if fault == "rejected_scope":
            session.get(AgentTask, job_id).memory = {"rejected_collection_scopes": [[observation["url"], groups[1]["label"]]]}
        if fault == "exhausted_budget":
            session.get(AgentTask, job_id).memory = {"enumeration_classification_calls": settings().agent_classification_max_calls}
        if fault == "source_uncertain":
            source.execution_state = {"uncertain_effect": True}
        if fault == "source_no_longer_verified":
            source.execution_state = {"objective_outcome": {"outcome": "verified_partial"}}
        if fault == "source_scope":
            episode.agent_id = "unrelated"
        if fault == "source_flags":
            episode.usefulness = -1
        if fault == "source_opt_in":
            session.get(AgentTask, row["source_job_id"]).options = {"memory_enabled": "false"}
        if fault == "target_uncertain":
            job.execution_state = {**job.execution_state, "uncertain_effect": True}
        session.flush()
        with pytest.raises(ValueError):
            proposal.recheck(session, job, GOAL, {}, observation, groups, proposal.decision)


@pytest.mark.parametrize("fault", ["compatibility_id", "equivalent_unicode", "compatibility_label",
                                   "compatibility_sensitive", "case_mismatch", "group_swapped"])
def test_ambiguous_forms_do_not_train_or_route(fault):
    observation, groups = page()
    objective = GOAL
    rows = groups[1]["records"]
    field = "Tag"
    if fault == "compatibility_id":
        rows[1]["segments"][1]["value"] = "Ｅ-31"
    if fault == "equivalent_unicode":
        rows[0]["segments"][1]["value"] = "Café"
        rows[1]["segments"][1]["value"] = "Cafe\u0301"
    if fault in {"compatibility_label", "compatibility_sensitive"}:
        field = "Ｆｕｎｃｔｉｏｎ" if fault == "compatibility_label" else "Ｐａｓｓｗｏｒｄ"
        for row in rows:
            row["segments"][1]["label"] = field
        objective = objective.replace("Tag", field)
    if fault == "case_mismatch":
        groups[1]["label"] = "PUMpſ"
    if fault == "group_swapped":
        groups[True] = {**groups[1], "id": True}
    observation["record_groups"] = summarize_structure(list(groups.values()))
    table = table_mapping.inspect_table(objective, observation, groups, limit=5)
    assert table_mapping.checked_capture(table, groups, field) is None


@pytest.mark.parametrize("state", [
    {"uncertain_effect": True},
    {"objective_outcome": {"outcome": "verified_partial"}},
    {"objective_outcome": {"outcome": "unresolved"}},
    {"objective_outcome": {"outcome": "verified_complete", "verified_count": 3, "required_count": 4}},
    {"objective_outcome": {"outcome": "verified_complete", "missing": ["record_count"]}},
    {"objective_outcome": []},
])
def test_uncertain_or_contradictory_publication_does_not_become_verified_experience(client, target, state):
    from sqlalchemy import select
    from app.cognition.memory import integration
    from test_stage4_skill_mapping import training

    identifier = training(target["id"])
    with transaction() as session:
        original = session.get(AgentTask, identifier)
        source = session.get(Job, identifier)
        job = Job(owner=source.owner, website_id=source.website_id, job_type="agent", status="completed",
                  snapshot={}, execution_state=state)
        session.add(job)
        session.flush()
        task = AgentTask(job_id=job.id, objective=original.objective, mode="autonomous", options=original.options,
                         memory=original.memory, result=original.result)
        session.add(task)
        session.flush()
        integration.task_outcome(session, job, task.objective, task.result)
        episode = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id))
        assert episode and episode.properties["outcome"] == "partial"
        assert episode.properties["worker_receipt"] == "unconfirmed"


def test_disapproved_source_cannot_propose_again_until_feedback_clears(client, target):
    site = target["id"]
    approved = active(client, site)
    with transaction() as session:
        episode = session.get(MemoryEntry, session.get(SkillRevision, approved["id"]).episode_id)
        path = f"/api/memory/v1/memories/{episode.id}/feedback"
        revision = episode.revision
    for value in (False, None):
        assert client.put(path, params={"namespace": site}, json={"revision": revision, "helpful": value}).status_code == 200
        assert bool(runtime.propose(current(site), "active", GOAL, {}, *page())) == (value is None)


@pytest.mark.parametrize("fault", ["uncertain", "absent_task", "opt_out"])
def test_importer_cannot_turn_a_missing_modern_task_into_verified_claims(client, target, monkeypatch, fault):
    from sqlalchemy import select
    from app.cognition.memory.integration import task_outcome
    from test_reviewed_skills import OWNER

    if fault == "opt_out":
        monkeypatch.setattr(settings(), "agent_memory_enabled", False)
    state = {"uncertain_effect": True} if fault == "uncertain" else {
        "objective_outcome": {"outcome": "verified_complete", "missing": []}}
    with transaction() as session:
        job = Job(owner=OWNER, website_id=target["id"], job_type="agent", status="completed", snapshot={},
                  execution_state=state)
        session.add(job)
        session.flush()
        task_outcome(session, job, "Review facility hours", {
            "claims": [{"text": "This facility operates on Sunday.", "evidence_ids": ["a"]}],
            "evidence": [{"id": "a"}]})
        items = list(session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id)))
        assert not items


def test_modern_outcome_cannot_silently_lose_its_worker_receipt(client, target):
    from sqlalchemy import select
    from app.cognition.memory.integration import task_outcome
    from test_stage4_skill_mapping import training

    identifier = training(target["id"])
    with transaction() as session:
        original = session.get(AgentTask, identifier)
        source = session.get(Job, identifier)
        job = Job(owner=source.owner, website_id=source.website_id, job_type="agent", status="completed", snapshot={},
                  execution_state={"objective_outcome": {"outcome": "verified_complete", "missing": []}})
        session.add(job)
        session.flush()
        task = AgentTask(job_id=job.id, objective=original.objective, mode="autonomous", options=original.options,
                         memory={k: v for k, v in original.memory.items() if k != "completion_digest"}, result=original.result)
        session.add(task)
        session.flush()
        task_outcome(session, job, task.objective, task.result)
        episode = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id))
        assert episode and episode.properties["outcome"] == "partial"
        assert episode.properties["worker_receipt"] == "unconfirmed"


@pytest.mark.parametrize("fault", ["missing_digest", "invalid_opt_in"])
def test_older_projection_cannot_bypass_worker_or_permission_review(client, target, fault):
    from test_reviewed_skills import API, finalize, review
    source, _ = finalize(target)
    item, = client.get(API).json()["items"]
    with transaction() as session:
        if fault == "missing_digest":
            session.get(Job, source).execution_state = {"objective_outcome": {"outcome": "verified_complete"}}
        else:
            session.get(AgentTask, source).options = {"memory_enabled": "false"}
    assert review(client, item).status_code == 422


@pytest.mark.parametrize("fault", ["different_owner", "different_site", "changed_result", "changed_objective",
                                   "missing_digest", "tombstone", "opt_out", "invalid_opt_in", "stale", "missing_task", None])
def test_legacy_adapter_preserves_expiry_and_never_deletes_an_ineligible_row(client, target, fault):
    import time
    from sqlalchemy import select
    from app.cognition.memory.integration import migrate_legacy
    from app.cognition.memory.service import source_key
    from app.db import AgentMemory, MemoryTombstone, Website
    from test_reviewed_skills import OWNER

    identifier = current(target["id"])
    with transaction() as session:
        job = session.get(Job, identifier)
        job.status = "completed"
        task = session.get(AgentTask, identifier)
        task.result = {"claims": [{"text": "This facility operates on Sunday.", "evidence_ids": ["a"]}],
                       "evidence": [{"id": "a", "quote": "This facility operates on Sunday.", "verification_status": "verified"}],
                       "verification": {"complete": True, "checks": [{"met": True, "evidence_ids": ["a"]}]}}
        old = AgentMemory(owner=OWNER, website_id=job.website_id, source_job_id=identifier,
                          objective=task.objective, content=task.result, expires_at=time.time() + 120)
        session.add(old)
        if fault == "different_owner":
            old.owner = "other"
        elif fault == "different_site":
            site = Website(owner=OWNER, name="Other", base_url="https://other.invalid", allowed_domains=[], configuration={})
            session.add(site)
            session.flush()
            old.website_id = site.id
        elif fault == "changed_result":
            old.content = {**old.content, "claims": []}
        elif fault == "changed_objective":
            old.objective = "Other request"
        elif fault == "missing_digest":
            job.execution_state = {"objective_outcome": {"outcome": "verified_complete"}}
        elif fault == "tombstone":
            session.add(MemoryTombstone(owner=OWNER, dedupe_key=source_key(OWNER, job.id), memory_id="forgotten"))
        elif fault == "opt_out":
            task.options = {"memory_enabled": False}
        elif fault == "invalid_opt_in":
            task.options = {"memory_enabled": "false"}
        elif fault == "stale":
            old.expires_at = time.time() - 1
        elif fault == "missing_task":
            session.delete(task)
        session.flush()
        migrated = migrate_legacy(session, OWNER, [old, old])
        session.flush()
        items = list(session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == identifier)))
        if fault:
            assert not migrated and session.get(AgentMemory, old.id) and not items
        else:
            assert migrated == 1 and session.get(AgentMemory, old.id) is None
            assert len(items) == 2 and all(entry.expires_at <= old.expires_at for entry in items)


def test_failure_history_requires_explicit_boolean_opt_in(client, target):
    from sqlalchemy import select
    from app.cognition.memory.experience import record_failed
    identifier = current(target["id"], options={"memory_enabled": "false"})
    with transaction() as session:
        job = session.get(Job, identifier)
        job.status = "failed"
        record_failed(session, job, session.get(AgentTask, identifier))
        assert not session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == identifier))
