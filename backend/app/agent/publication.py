"""Recheck the authority of a finished browser task at worker handoff."""

from dataclasses import dataclass
import math
import time

from sqlalchemy import select, text

from ..automation import get_policy
from ..config import settings
from ..db import AgentStep, AutomationControl, Website
from .review_protocol import digest


class DeadlineExpired(TimeoutError):
    """Final storage or recording steps exhausted the publication budget."""


def commit_fence(session, lease_until, deadline=None):
    """Flush all pending writes before checking time one last time under lock."""
    session.flush()
    now = time.time()
    if lease_until <= now:
        raise InterruptedError("Lease expired during publication")
    if deadline is not None and deadline <= now:
        raise DeadlineExpired


def lock_controls(session):
    """Follow the emergency-stop transaction's control-before-job lock order."""
    if session.get_bind().dialect.name == "postgresql":
        row = session.scalar(select(AutomationControl.id).where(AutomationControl.id == 1).with_for_update(read=True))
        if row is None:
            # An operator may be creating the singleton for the first time.
            # Lock that gap too and read policy only after taking the job lock.
            session.execute(text("LOCK TABLE automation_control IN SHARE MODE"))
    # SQLite's first write is owned_job(write=True), before the policy read.


def _contract(job, task):
    return digest([
        job.id, job.job_type, job.owner, job.website_id, job.snapshot, job.started_at, job.payload_hash,
        job.depends_on, job.manual_release, task.job_id, task.objective, task.mode, task.options,
    ])


_LIMITS = ("max_steps", "max_tokens", "max_model_calls", "deadline")


@dataclass(frozen=True, slots=True)
class Authority:
    """In-process reference for this lease. No new permission or persisted secret."""

    contract: str
    ceilings: tuple

    @classmethod
    def bind(cls, job, task):
        # Runner initialization commits the initial envelope. Resolving a
        # route may tighten it later without changing the submitted options.
        budget = task.memory["adaptive_budget"]
        return cls(_contract(job, task), tuple(budget[key] for key in _LIMITS))

    def within_budget(self, job, task, runner):
        budget = task.memory["adaptive_budget"]
        if (digest(budget) != digest(runner.memory["adaptive_budget"])
                or budget["deadline"] != runner.deadline or budget["deadline"] <= time.time()):
            return False
        for key, ceiling in zip(_LIMITS, self.ceilings):
            value = budget[key]
            types = (float, int) if key == "deadline" else (int,)
            if type(value) not in types or not math.isfinite(value) or not 0 < value <= ceiling:
                return False
        options = {
            **task.options, "max_tokens": budget["max_tokens"], "max_steps": budget["max_steps"],
            "session_persistence": bool(task.options.get("session_persistence") and settings().browser_session_persistence),
        }
        used = job.execution_state.get("observed_steps", 0)
        return (digest(options) == digest(runner.options)
                and type(used) is int and 0 <= used <= budget["max_steps"]
                and 0 <= task.model_calls <= budget["max_model_calls"]
                and min(task.prompt_tokens, task.completion_tokens) >= 0
                and task.prompt_tokens + task.completion_tokens <= budget["max_tokens"])

    def gate(self, session, job, task, runner, status):
        """Return an override only when the worker may not publish normally."""
        policy = get_policy(session)
        # The policy's enabled flag governs automatic pickup. An explicitly
        # released job still respects all active disable, pause and stop gates.
        if (status == "cancelled" or job.cancel_requested or policy.emergency_stop
                or "agent" in policy.disabled or job.website_id in policy.disabled_websites):
            return "cancelled"
        try:
            if (self.contract != _contract(job, task) or job.job_type != "agent"
                    or job.id != runner.id or job.lease_token != runner.token
                    or job.owner != runner.memory_owner or job.website_id != runner.memory_namespace
                    or task.mode != runner.mode or task.objective != runner.objective
                    or digest(job.snapshot) != digest(runner.snapshot)
                    or session.scalar(select(Website.owner).where(Website.id == job.website_id)
                                      .with_for_update(read=True)) != job.owner):
                return "failed"
            if status == "retry_browser":
                return None
            if job.status not in {"running", "paused"} or task.pending_step_id is not None:
                return "failed"
            if status != "completed":
                if (job.pause_requested or policy.paused or job.status == "paused"
                        or "adaptive_budget" in task.memory
                        and digest(task.memory["adaptive_budget"]) != digest(runner.memory["adaptive_budget"])):
                    return "failed"
                return None
            if (not self.within_budget(job, task, runner) or session.scalar(select(AgentStep.id).where(
                    AgentStep.job_id == job.id, AgentStep.status.in_(("executing", "waiting_user")),
            ).limit(1)) is not None):
                return "failed"
            if job.pause_requested or policy.paused:
                return "paused"
            # An approval may be retired while the independent verifier is
            # working. Hold the owner's policy lock through final publication.
            selected = getattr(runner, "reviewed_field", None)
            if selected or (getattr(runner, "verified_result", None) or {}).get("decision_origin") == "reviewed_field_skill":
                if not selected or not selected.recheck(session, job, runner, publish=True):
                    return "failed"
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            return "failed"
        return None
