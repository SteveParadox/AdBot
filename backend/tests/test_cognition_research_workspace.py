"""Native collaboration regression tests without a separate database."""
from types import SimpleNamespace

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
            "verification": {"complete": True, "checks": []},
            "claims": [{"text": text, "evidence_ids": ["e"]}],
            "evidence": [{"id": "e", "url": "https://" + host, "quote": text}],
        },
    )
    return job, task


class FakeSession:
    def __init__(self, jobs):
        self.jobs = jobs

    def get(self, model, key):
        return self.jobs.get(key)


def test_native_dependency_states():
    plan = manifest()
    parent, _ = record("r", plan, "queued")
    child, _ = record("v", plan, "queued")
    session = FakeSession({"r": parent})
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
