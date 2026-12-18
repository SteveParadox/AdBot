"""A lease loss is not evidence of retry exhaustion or of a completed external action."""
import pytest
from sqlalchemy import select

from app import jobs, worker
from app.api_support import output
from app.db import AgentStep, AgentTask, AutomationEvent, Job, transaction
from app.failures import diagnose
from test_stage4_lease_coordination import active, one_slot, shorten  # noqa: F401


def expire(pair, *, previous=0):
    shorten(pair, -1, assignment=False)
    jobs.recover_expired()
    jobs.recover_expired()
    assert not jobs.heartbeat(*pair)
    with transaction() as db:
        job = db.get(Job, pair[0])
        recovered = db.scalars(select(AutomationEvent).where(
            AutomationEvent.job_id == pair[0], AutomationEvent.event_type == "recovered"
        ).order_by(AutomationEvent.id)).all()
        assert len(recovered) == previous + 1 and recovered[-1].details["status"] == job.status
        assert job.lease_token is None and job.lease_until == 0
        return output(job)


@pytest.mark.parametrize("kind", ["agent", "crawl", "export", "research"])
@pytest.mark.parametrize("spent", [0, 3])
def test_cancelled_claim_has_no_stale_failure_or_retry_advice(kind, spent):
    if kind == "research":
        with transaction() as db:
            db.add(Job(owner="synthetic", job_type=kind, snapshot={"allowed_domains": []}))
        pair = jobs.claim()
    else:
        pair = active(kind)
    with transaction() as db:
        job = db.get(Job, pair[0])
        job.cancel_requested = True
        job.retry_count = spent
        if spent:
            job.error_message = "Browser disconnected"
            job.execution_state = {"failure": {"category": "browser", "automatic_retry_scheduled": True}}
        if kind == "research":
            job.execution_state = {**job.execution_state, "research_checkpoint": {"test": True}}
    public = expire(pair)
    assert public["status"] == "cancelled" and public["completed_at"]
    assert public["error_message"] is None and public["failure"] is None
    assert public["retry_count"] == spent + 1 and jobs.claim() is None
    if kind == "research":
        with transaction() as db:
            assert "research_checkpoint" not in db.get(Job, pair[0]).execution_state


def test_worker_loss_requeues_until_the_retry_limit():
    pair = active("export")
    for attempt in range(3):
        public = expire(pair, previous=attempt)
        assert public["status"] == "queued" and public["retry_count"] == attempt + 1
        assert not public["error_message"] and not public["failure"]
        new = jobs.claim()
        assert new[0] == pair[0] and new[1] != pair[1]
        pair = new
    public = expire(pair, previous=3)
    assert public["status"] == "failed" and "recovery limit" in public["error_message"]
    failure = public["failure"]
    assert failure["stage"] == "worker_recovery"
    assert not failure["automatic_retry_scheduled"] and not failure["retry_eligible"]
    assert jobs.claim() is None


@pytest.mark.parametrize("cancel", [True, False])
@pytest.mark.parametrize("source", ["executing", "pending_receipt", "damaged_receipt", "workflow"])
def test_uncertain_effect_survives_cancellation_and_retry_exhaustion(source, cancel):
    agent = source != "workflow"
    pair = active("agent" if agent else "workflow")
    with transaction() as db:
        job = db.get(Job, pair[0])
        job.cancel_requested = cancel
        job.retry_count = 3
        if not agent:
            job.snapshot = {**job.snapshot, "workflow": {"steps": [{"action": "CLICK"}]}}
        elif source == "damaged_receipt":
            job.execution_state = {"effect_ledger": {"incomplete": {}}}
        else:
            step = AgentStep(job_id=job.id, number=1, observation={}, status="executing", decision={"decision": "CLICK"})
            db.add(step)
            db.flush()
            if source == "pending_receipt":
                job.execution_state = {"effect_ledger": {"a" * 64: {
                    "step_id": step.id, "operation": "register", "status": "in_flight", "grant": "b" * 64}}}
                step.status = "succeeded"
                db.add(AgentStep(job_id=job.id, number=2, observation={}, status="succeeded", decision={"decision": "OBSERVE"}))
    public = expire(pair)
    assert public["status"] == ("cancelled" if cancel else "failed")
    assert jobs.claim() is None and "recovery limit" not in public["error_message"]
    if agent:
        assert public["execution_state"]["objective_outcome"]["outcome"] == "external_outcome_unknown"
        assert "effect_ledger" not in public["execution_state"]
        with transaction() as db:
            assert db.get(AgentTask, pair[0]).pending_step_id is None
            if source == "pending_receipt":
                ledger = db.get(Job, pair[0]).execution_state["effect_ledger"]
                assert ledger["a" * 64]["status"] == "in_flight"
    failure = public["failure"]
    assert failure["category"] == "uncertain_submission"
    assert not failure["automatic_retry_scheduled"] and not failure["retry_eligible"]


def test_pending_approval_is_not_a_dispatched_effect_and_confirmed_receipts_survive():
    pair = active()
    ledger = {"a" * 64: {"step_id": 1, "operation": "register", "status": "confirmed", "grant": "b" * 64,
                         "response": 201, "confirmation_digest": "c" * 64}}
    with transaction() as db:
        job = db.get(Job, pair[0])
        job.cancel_requested = True
        job.status = "waiting_user"
        job.execution_state = {"effect_ledger": ledger}
        step = AgentStep(job_id=job.id, number=2, observation={}, status="waiting_user", decision={"decision": "CLICK"})
        db.add(step)
        db.flush()
        db.get(AgentTask, job.id).pending_step_id = step.id
        step_id = step.id
    public = expire(pair)
    assert public["status"] == "cancelled" and public["failure"] is None
    assert public["execution_state"]["objective_outcome"]["outcome"] not in ("verified_complete", "external_outcome_unknown")
    with transaction() as db:
        assert db.get(AgentStep, step_id).outcome["uncertain_submission"] is False
        assert db.get(AgentTask, pair[0]).pending_step_id is None
        assert db.get(Job, pair[0]).execution_state["effect_ledger"] == ledger
    assert jobs.claim() is None


async def test_overdue_redelivery_reports_timeout_and_preserves_format_diagnosis():
    pair = active("export")
    with transaction() as db:
        job = db.get(Job, pair[0])
        assert diagnose(db, job, "Export receipt could not be verified")["category"] == "export"
        job.started_at -= job.snapshot["configuration"]["max_duration_seconds"] + 1
    assert expire(pair)["status"] == "queued"
    other = jobs.claim()
    await worker.execute(*other)
    with transaction() as db:
        public = output(db.get(Job, pair[0]))
        assert public["status"] == "failed" and public["failure"]["category"] == "timeout"
        assert not public["failure"]["automatic_retry_scheduled"]
