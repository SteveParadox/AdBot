"""Native collaboration regression tests without a separate database."""
from types import SimpleNamespace

import pytest

from app.config import settings
from app.db import AgentTask, Job, Session
from sqlalchemy import func, select

from app.cognition.orchestration.workspace import KEY, assemble_report, dependency_state, runtime_allocation


def manifest():
    return {
        "id": "r", "objective": "Compare published facts",
        "budget": {"tokens": 5000, "steps": 30, "pages": 10, "seconds": 300},
        "members": [
            {"job_id": "r", "role": "researcher", "dependencies": [],
             "allocation": {"tokens": 2500, "steps": 15, "pages": 5, "seconds": 150}},
            {"job_id": "v", "role": "verifier", "dependencies": ["r"],
             "allocation": {"tokens": 2500, "steps": 15, "pages": 5, "seconds": 150}},
        ],
    }


def record(identifier, plan, status="completed", host="example.com", text="Figure is 42"):
    job = SimpleNamespace(
        id=identifier, owner="owner", website_id="site", snapshot={KEY: plan, "configuration": {"max_pages": 5, "max_duration_seconds": 150}},
        status=status, cancel_requested=False, retry_count=0, pages_visited=2,
        action_index=3, started_at=None if status == "queued" else 10,
        completed_at=None if status == "queued" else 20,
    )
    task = SimpleNamespace(
        prompt_tokens=100, completion_tokens=50,
        options={"max_tokens": 2500, "max_steps": 15},
        result={
            "verification": {"complete": True, "checks": [{"criterion": "Published figure", "met": True,
                                                                  "evidence_ids": ["e"]}]},
            "claims": [{"text": text, "evidence_ids": ["e"]}],
            "evidence": [{"id": "e", "url": "https://" + host, "quote": text}],
        },
    )
    return job, task


class FakeSession:
    def __init__(self, jobs, tasks):
        self.jobs = jobs
        self.tasks = tasks

    def get(self, model, key):
        return (self.tasks if model is AgentTask else self.jobs).get(key)


def test_native_dependency_states(monkeypatch):
    monkeypatch.setattr(settings(), "agent_collaboration_enabled", True)
    plan = manifest()
    parent, task = record("r", plan, "queued")
    child, child_task = record("v", plan, "queued")
    session = FakeSession({"r": parent}, {"r": task, "v": child_task})
    assert dependency_state(session, child) == "waiting"
    parent.status = "completed"
    assert dependency_state(session, child) == "ready"
    parent.status = "failed"
    assert dependency_state(session, child) == "blocked"
    parent.status = "completed"
    parent.owner = "another-workspace"
    assert dependency_state(session, child) == "blocked"


def test_native_report_and_usage():
    plan = manifest()
    rows = {"r": record("r", plan), "v": record("v", plan, host="example.org")}
    result = assemble_report(plan, rows)
    assert result["complete"]
    assert result["usage"] == {"tokens": 300, "pages": 4, "steps": 6, "seconds": 20}
    assert result["claims"][0]["status"] == "cross_source_candidate"
    assert len(result["claims"][0]["findings"]) == 2


def test_same_host_does_not_count_as_cross_source():
    plan = manifest()
    result = assemble_report(plan, {"r": record("r", plan),
                                    "v": record("v", plan, host="www.example.com")})
    assert result["claims"][0]["status"] == "single_agent_verified"


def test_incomplete_members_do_not_publish_verified_claims():
    plan = manifest()
    result = assemble_report(plan, {"r": record("r", plan),
                                    "v": record("v", plan, status="failed")})
    assert not result["complete"]
    assert result["terminal"]
    assert len(result["claims"][0]["findings"]) == 1


def test_missing_evidence_is_not_published():
    plan = manifest()
    job, task = record("r", plan)
    task.result["evidence"] = []
    result = assemble_report(plan, {"r": (job, task), "v": record("v", plan, status="failed")})
    assert result["claims"] == []


def test_invalid_completed_member_blocks_dependents(monkeypatch):
    monkeypatch.setattr(settings(), "agent_collaboration_enabled", True)
    plan = manifest()
    parent, task = record("r", plan)
    child, _ = record("v", plan, "queued")
    task.result["evidence"] = []
    assert dependency_state(FakeSession({"r": parent}, {"r": task, "v": child_task}), child) == "blocked"


def test_report_incomplete_when_citation_is_missing_or_budget_exceeded():
    plan = manifest()
    rows = {"r": record("r", plan), "v": record("v", plan)}
    rows["r"][1].result["claims"][0]["evidence_ids"] = ["missing"]
    assert not assemble_report(plan, rows)["complete"]
    rows["r"][1].result["claims"][0]["evidence_ids"] = ["e"]
    rows["r"][1].prompt_tokens = 6000
    result = assemble_report(plan, rows, step_counts={"r": 3, "v": 5})
    assert result["usage"]["steps"] == 8
    assert result["over_budget"] == ["tokens"]
    assert not result["complete"]


def test_conflicting_native_checks_retained_from_failed_job():
    plan = manifest()
    rows = {"r": record("r", plan), "v": record("v", plan, status="failed")}
    rows["v"][1].result["verification"]["complete"] = False
    rows["v"][1].result["verification"]["checks"][0]["met"] = False
    result = assemble_report(plan, rows)
    assert len(result["criterion_disagreements"]) == 1
    assert not result["complete"]


def payload(target):
    return {
        "website_id": target["id"], "objective": "Compare published facts",
        "members": [
            {"item_id": "r", "role": "researcher", "objective": "Collect published facts",
             "max_steps": 5, "max_tokens": 2000},
            {"item_id": "v", "role": "verifier", "objective": "Verify published facts",
             "max_steps": 5, "max_tokens": 2000, "dependencies": ["r"]},
        ],
        "budget": {"tokens": 4000, "steps": 10, "pages": 20, "seconds": 40},
    }


def test_atomic_group_creation_replay_and_rollback(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "agent_collaboration_enabled", True)
    monkeypatch.setattr(settings(), "ai_provider", "local")
    body = payload(target)
    headers = {"Idempotency-Key": "test-group"}
    result = client.post("/api/agent/collaborations", json=body, headers=headers)
    assert result.status_code == 201, result.text
    plan = result.json()
    assert client.post("/api/agent/collaborations", json=body, headers=headers).json() == plan
    with Session() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 2
        for member in plan["members"]:
            job = session.get(Job, member["job_id"])
            assert job.snapshot[KEY] == plan
    body["budget"]["tokens"] = 3999
    assert client.post("/api/agent/collaborations", json=body, headers=headers).status_code == 409
    assert client.post("/api/agent/collaborations", json=body,
                       headers={"Idempotency-Key": "too-small"}).status_code == 409
    with Session() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 2


def test_disabled_collaboration_creates_no_jobs(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "agent_collaboration_enabled", False)
    response = client.post("/api/agent/collaborations", json=payload(target),
                           headers={"Idempotency-Key": "disabled"})
    assert response.status_code == 403
    with Session() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 0


def test_budget_partitions_cannot_be_borrowed_or_expanded():
    plan = manifest()
    job, task = record("r", plan)
    assert runtime_allocation(job, task)["tokens"] == 2500
    task.options["max_tokens"] = 2501
    with pytest.raises(ValueError, match="differ"):
        runtime_allocation(job, task)
    task.options["max_tokens"] = 2500
    plan["members"][1]["allocation"]["tokens"] = 2501
    with pytest.raises(ValueError, match="aggregate"):
        runtime_allocation(job, task)


def test_handoff_keeps_upstream_evidence_separate(monkeypatch):
    from app.cognition.orchestration import analysis

    plan = manifest()
    parent, task = record("r", plan)
    child, child_task = record("v", plan, "queued")
    monkeypatch.setattr(analysis, "_member", lambda session, owner, identifier: (parent, task))
    packet = analysis.handoff(None, child)
    assert packet["role"] == "verifier"
    assert len(packet["findings"]) == 1
    assert packet["findings"][0]["job_id"] == "r"
    assert packet["findings"][0]["evidence"][0]["id"] == "e"
    assert child_task.result["claims"][0]["evidence_ids"] == ["e"]
    parent.owner = "other"
    # The native _member query is responsible for owner filtering; mismatched
    # site/manifest is additionally rejected inside the handoff.
    parent.website_id = "other-site"
    with pytest.raises(ValueError, match="scope"):
        analysis.handoff(None, child)


def test_semantic_review_rejects_fabricated_citations_and_duplicate_pairs():
    from app.cognition.orchestration.analysis import Review, validate_review

    packet = {"findings": [{"id": "a", "job_id": "r"}, {"id": "b", "job_id": "v"}],
              "truncated": False, "total_findings": 2}
    review = Review.model_validate({
        "comparisons": [{"left": "a", "right": "b", "relation": "contradiction",
                         "explanation": "Same subject, different value"}],
        "sections": [{"text": "Sources disagree.", "finding_ids": ["a", "b"]}],
    })
    assert validate_review(review, packet)["comparisons"][0]["relation"] == "contradiction"
    review.sections[0].finding_ids = ["invented"]
    with pytest.raises(ValueError, match="citation"):
        validate_review(review, packet)
    review.sections[0].finding_ids = ["a"]
    review.comparisons.append(review.comparisons[0])
    with pytest.raises(ValueError, match="comparison"):
        validate_review(review, packet)


def test_narrative_requires_independent_evidence_verification():
    from app.agent.contracts import Verification
    from app.cognition.orchestration.analysis import verification_payload, verified_sections

    assessment = {"sections": [{"text": "Figure is 42", "finding_ids": ["a"]}],
                  "findings": [{"id": "a", "evidence": [{"id": "e", "url": "https://example.com",
                                                         "quote": "Figure is 42"}]}]}
    payload = verification_payload(assessment)
    verification = Verification.model_validate({"complete": True, "explanation": "Supported",
        "checks": [{"criterion": "Section 1: Figure is 42", "met": True, "evidence_ids": ["a-0"]}]})
    assert verified_sections(assessment, verification, payload)
    verification.checks[0].evidence_ids = ["unrelated"]
    assert not verified_sections(assessment, verification, payload)


def test_live_token_reservations_cannot_cross_allocations(client, target, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace
    import time
    from app.agent.model import ModelBudgetExceeded
    from app.agent.runner import AgentRunner
    from app.db import transaction

    monkeypatch.setattr(settings(), "agent_collaboration_enabled", True)
    monkeypatch.setattr(settings(), "ai_provider", "local")
    response = client.post("/api/agent/collaborations", json=payload(target),
                           headers={"Idempotency-Key": "live-reservations"})
    assert response.status_code == 201, response.text
    identifiers = [m["job_id"] for m in response.json()["members"]]
    with transaction() as session:
        for identifier in identifiers:
            job = session.get(Job, identifier)
            job.status = "running"
            job.lease_token = "lease-" + identifier
            job.lease_until = time.time() + 120
            job.started_at = time.time()

    def reserve(identifier):
        runner = SimpleNamespace(id=identifier, token="lease-" + identifier,
                                 options={"max_tokens": 2000}, fallback_notified=0)
        with transaction() as session:
            AgentRunner.account(runner, 1000, 1000, 0, True, {"purpose": "verify"}, session=session)
        with pytest.raises(ModelBudgetExceeded):
            with transaction() as session:
                AgentRunner.account(runner, 1, 1, 0, True, {"purpose": "verify"}, session=session)

    # SQLite has no SELECT FOR UPDATE row locks; serialize this assertion there.
    # PostgreSQL fixtures exercise both independently allocated members concurrently.
    from app.db import engine
    if engine.dialect.name == "postgresql":
        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(reserve, identifiers))
    else:
        for identifier in identifiers:
            reserve(identifier)
    with Session() as session:
        tasks = [session.get(AgentTask, identifier) for identifier in identifiers]
        assert sum(t.prompt_tokens + t.completion_tokens for t in tasks) == 4000
