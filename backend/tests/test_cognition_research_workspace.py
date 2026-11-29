"""Native collaboration regression tests without a separate database."""
from types import SimpleNamespace

from app.config import settings
from app.db import AgentTask, Job, Session
from sqlalchemy import func, select

from app.cognition.orchestration.workspace import KEY, assemble_report, dependency_state


def manifest():
    return {
        "id": "r", "objective": "Compare published facts",
        "budget": {"tokens": 5000, "steps": 30, "pages": 10, "seconds": 300},
        "members": [
            {"job_id": "r", "role": "researcher", "dependencies": []},
            {"job_id": "v", "role": "verifier", "dependencies": ["r"]},
        ],
    }


def record(identifier, plan, status="completed", host="example.com", text="Figure is 42"):
    job = SimpleNamespace(
        id=identifier, owner="owner", website_id="site", snapshot={KEY: plan},
        status=status, cancel_requested=False, retry_count=0, pages_visited=2,
        action_index=3, started_at=10, completed_at=20,
    )
    task = SimpleNamespace(
        prompt_tokens=100, completion_tokens=50,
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
    child, _ = record("v", plan, "queued")
    session = FakeSession({"r": parent}, {"r": task})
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
    assert dependency_state(FakeSession({"r": parent}, {"r": task}), child) == "blocked"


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
