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
                                   "source_no_longer_verified", "source_scope", "source_flags", "target_uncertain"])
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
        if fault == "source_uncertain":
            source.execution_state = {"uncertain_effect": True}
        if fault == "source_no_longer_verified":
            source.execution_state = {"objective_outcome": {"outcome": "verified_partial"}}
        if fault == "source_scope":
            episode.agent_id = "unrelated"
        if fault == "source_flags":
            episode.usefulness = -1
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
