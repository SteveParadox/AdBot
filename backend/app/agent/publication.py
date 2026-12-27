"""Recheck an agent or public research task's authority at worker handoff."""

from dataclasses import dataclass
import math
import time

from sqlalchemy import select, text

from ..automation import get_policy
from ..config import settings
from ..db import AgentStep, AgentTask, AutomationControl, ResearchTask, Website
from .review_protocol import digest

TASK_MODELS = {"agent": AgentTask, "research": ResearchTask}


class DeadlineExpired(TimeoutError):
    """Final storage or recording steps exhausted the publication budget."""


class ProjectionChanged(RuntimeError):
    """Storage no longer agrees with the verified response."""


def commit_fence(session, lease_until, deadline=None, *, research=None):
    """Flush all pending writes before checking time one last time under lock."""
    session.flush()
    now = time.time()
    if lease_until <= now:
        raise InterruptedError("Lease expired during publication")
    if deadline is not None and deadline <= now:
        raise DeadlineExpired
    if research is not None:
        from ..research.publication import observations_current
        if not observations_current(research, now):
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


def review_window(session, identifier, token):
    """Lock the current review and its authority without extending the worker lease."""
    from ..jobs import admission_deadline, owned_job

    lock_controls(session)
    job = owned_job(session, identifier, token, write=True)
    task = session.get(AgentTask, identifier, with_for_update=True, populate_existing=True)
    lease = admission_deadline(session, job)
    policy = get_policy(session)
    # Pausing preserves the operator's ability to respond. Dispatch checks
    # pause separately and cannot spend the approval until after resumption.
    if (not task or job.job_type != "agent" or job.cancel_requested or policy.emergency_stop
            or "agent" in policy.disabled or job.website_id in policy.disabled_websites
            or not isinstance(task.memory, dict)):
        raise InterruptedError("Review authority withdrawn")
    budget = task.memory.get("adaptive_budget")
    deadline = budget.get("deadline") if isinstance(budget, dict) else None
    if type(deadline) not in (int, float) or not math.isfinite(deadline):
        raise InterruptedError("Review deadline missing")
    deadline = min(deadline, job.started_at + job.snapshot["configuration"]["max_duration_seconds"])
    if deadline <= time.time():
        raise DeadlineExpired
    return job, task, lease, deadline


def _contract(job, task):
    if isinstance(task, ResearchTask):
        from ..research.checkpoint import policy_stamp
        request = [task.question, task.mode, task.intent, task.conversation_id, task.created_at,
                   task.budget, policy_stamp()]
    else:
        request = [task.objective, task.mode, task.options]
    return digest([
        job.id, job.job_type, job.owner, job.website_id, job.snapshot, job.started_at, job.payload_hash,
        job.depends_on, job.manual_release, task.job_id, *request,
    ])


_LIMITS = ("max_steps", "max_tokens", "max_model_calls", "deadline")


@dataclass(frozen=True, slots=True)
class Authority:
    """In-process reference for this lease. No new permission or persisted secret."""

    contract: str
    ceilings: tuple
    kind: str = "agent"
    memory_enabled: bool = False

    @classmethod
    def bind(cls, job, task, runner):
        if isinstance(task, ResearchTask):
            # Public research does not adjust the original budget after
            # admission. Its entire envelope is bound to the original request.
            return cls(_contract(job, task), (), "research")
        # Runner initialization commits the initial envelope. Resolving a
        # route may tighten it later without changing the submitted options.
        budget = task.memory["adaptive_budget"]
        # A claim can be paused before initialization or an operator may
        # turn off recall. Freeze the narrower capability before dispatch.
        # The submitted preference remains independently bound in contract.
        from .adaptive.contract import bound
        permitted = (task.options.get("memory_enabled") is True
                     and not bound(job, task)
                     and runner.options.get("memory_enabled") is True
                     and settings().agent_memory_enabled)
        return cls(_contract(job, task), tuple(budget[key] for key in _LIMITS), memory_enabled=permitted)

    def within_budget(self, job, task, runner):
        if hasattr(runner, "evaluator"):
            from .adaptive.advice import permit
            from .adaptive.limits import current
            try:
                current(job, task, runner)
                permit(job, task)
            except (InterruptedError, PermissionError):
                return False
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
            "memory_enabled": self.memory_enabled,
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
                or self.kind in policy.disabled or job.website_id in policy.disabled_websites
                or self.kind == "research" and not settings().research_enabled):
            return "cancelled"
        try:
            if (self.contract != _contract(job, task) or job.job_type != self.kind
                    or job.id != task.job_id or job.id != runner.id or job.lease_token != runner.token):
                return "failed"
            if self.kind == "research":
                from ..research.publication import authorized, publishable
                if not authorized(session, job, task, runner, time.time()):
                    return "failed"
                if status != "completed":
                    return None
                if job.pause_requested or policy.paused:
                    return "paused"
                return None if publishable(runner, time.time()) else "failed"
            if (job.owner != runner.memory_owner or job.website_id != runner.memory_namespace
                    or task.mode != runner.mode or task.objective != runner.objective
                    or digest(job.snapshot) != digest(runner.snapshot)
                    or session.scalar(select(Website.owner).where(Website.id == job.website_id)
                                      .with_for_update(read=True)) != job.owner):
                return "failed"
            if status == "retry_browser":
                return None
            from .adaptive.contract import bound, validate_scope
            if bound(job, task) or hasattr(runner, "evaluator"):
                if not settings().adaptive_intelligence:
                    return "failed"
                for snapshot in (task.memory, runner.memory):
                    definition = validate_scope(snapshot, job, task)
                if status == "completed" and (getattr(runner, "verified_result", None) or {}).get(
                        "evaluator_digest") != definition.identity:
                    return "failed"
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
            from .source_scope import confirmed
            if not confirmed(session, task, runner):
                return "failed"
            if ("export_request" in job.execution_state or "export_receipt" in job.execution_state
                    or (getattr(runner, "verified_result", None) or {}).get("artifact")):
                from ..extraction.exporter import published
                if not published(session, job):
                    return "failed"
            # An approval may be retired while the independent verifier is
            # working. Hold the owner's policy lock through final publication.
            selected = getattr(runner, "reviewed_field", None)
            if selected or (getattr(runner, "verified_result", None) or {}).get("decision_origin") == "reviewed_field_skill":
                if not selected or not selected.recheck(session, job, runner, publish=True):
                    return "failed"
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            return "failed"
        return None
