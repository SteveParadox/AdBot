"""Simulated response lost on either side of a transaction, followed by lease loss."""

import json
import os
import time
import pytest
from app.agent import effects
from app.db import AgentStep, AgentTask, Job, transaction
from app.jobs import claim, heartbeat, recover_expired
from app.security import PolicyError
from test_effect_receipts import live, agent_config, reserve, setup_step, PROOF  # noqa: F401


@pytest.mark.parametrize("cancel", [False, True])
@pytest.mark.parametrize("rollback", [False, True])
def test_loss(live, cancel, rollback):  # noqa: F811
    key = reserve(live)
    assert effects.handoff(*live, key) == "register"
    result = {
        "write_response_status": 201,
        "verified": True,
        "confirmed_operation": "register",
        "confirmation_digest": PROOF,
    }
    with pytest.raises(RuntimeError, match="lost"):
        with transaction() as s:
            job = s.get(Job, live[0])
            step = s.get(AgentStep, live[2])
            effects.reconcile(job, step, key, result)
            step.status = "succeeded"
            step.outcome = {"interaction": result}
            s.flush()
            if rollback:
                raise RuntimeError("lost before commit")
        raise RuntimeError("lost after commit")
    with transaction() as s:
        job = s.get(Job, live[0])
        job.cancel_requested = cancel
        job.lease_until = time.time() - 1
    recover_expired()
    recover_expired()
    assert not heartbeat(*live[:2])
    with transaction() as s:
        job = s.get(Job, live[0])
        step = s.get(AgentStep, live[2])
        task = s.get(AgentTask, live[0])
        assert effects.check_receipts(s, job, task) == (not rollback)
        assert effects.uncertain(job.execution_state) == rollback
        assert job.retry_count == 1
        assert job.status == (
            "cancelled" if cancel else "failed" if rollback else "queued"
        )
        assert step.status == ("interrupted" if rollback else "succeeded")
        if rollback:
            assert (
                job.execution_state["objective_outcome"]["outcome"]
                == "external_outcome_unknown"
            )
        report = dict(
            cancel=cancel,
            rollback=rollback,
            step=step.status,
            status=job.status,
            summary=effects.summary(job.execution_state),
        )
    pair = claim()
    if cancel or rollback:
        assert not pair
    else:
        assert pair[0] == live[0] and pair[1] != live[1]
        with pytest.raises(PolicyError):
            reserve((*pair, setup_step(pair[0], 2)), body=b"number=3")
        with transaction() as s:
            job = s.get(Job, pair[0])
            report["after_next_attempt"] = effects.summary(job.execution_state)
            assert report["after_next_attempt"]["blocked_duplicates"] == 1
            assert effects.check_receipts(s, job, s.get(AgentTask, pair[0]))
    with open(os.environ["OUT"], "a") as f:
        print(json.dumps(report, sort_keys=True), file=f)
