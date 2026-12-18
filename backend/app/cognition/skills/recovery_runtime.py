"""Spend at most one already-budgeted observation on an approved render pattern."""
from dataclasses import dataclass, field
from hashlib import sha256
import time

from ...agent.budgeting import model_call_available
from ...agent.contracts import Decision
from ...agent.review_protocol import digest
from ...config import settings
from ...db import SkillRevision, transaction
from ...jobs import owned_job
from . import field_runtime, recovery, recovery_registry, registry
from .contracts import lookup_dispatch_stamp


_INVALID = (AttributeError, KeyError, TypeError, ValueError, IndexError, StopIteration)


def blocked(budget, denied_tokens):
    """Never replace a feasible model choice. Later deterministic work can need every step."""
    calls, steps = budget.get("max_model_calls"), budget.get("max_steps")
    if (budget.get("tier") != "simple" or type(calls) is not int or type(steps) is not int
            or calls < 2 or steps < 2):
        return False
    if denied_tokens is None:
        return not model_call_available(budget, 0, "decide")
    # This is the allowance on the actual pre-dispatch token rejection,
    # after any ordinary provider compaction attempt has been exhausted.
    return (type(denied_tokens) is int and 0 <= denied_tokens < budget["max_tokens"]
            and model_call_available(budget, 0, "decide"))


def _unused(runner, task, denied_tokens):
    if (any(type(n) is not int or n != 0 for n in (task.model_calls, task.prompt_tokens, task.completion_tokens))
            or task.model_latency_ms != 0 or "model_usage" in task.memory
            or any("model_requests" in m for m in (task.memory, runner.memory))):
        return False
    if "model_usage" not in runner.memory:
        return True
    # ask_model records a client snapshot in finally even on a rejected
    # admission. Only the exact, unused client is valid in this case.
    totals = runner.model.usage_totals
    expected = {"reported_input", "reported_output", "estimated_input", "estimated_output",
                "reasoning_tokens", "cached_tokens"}
    return (denied_tokens is not None and set(totals) == expected
            and all(type(n) is int and n == 0 for n in totals.values())
            and digest(runner.memory["model_usage"]) == digest({runner.model.usage_id: totals}))


def _current(session, job, runner, step_id, observation, denied_tokens):
    scope = field_runtime.current_scope(session, job, runner, step_id, status="observed")
    if not scope:
        return None
    task, step, origin, lease_end = scope
    budget = task.memory["adaptive_budget"]
    if (settings().ai_provider == "disabled" or job.retry_count or job.snapshot.get("extraction")
            or step.approved is not None or step.user_answer != "" or step.outcome
            or not _unused(runner, task, denied_tokens)
            or any(m.get(k) for m in (task.memory, runner.memory)
                   for k in ("evidence", "recent_actions", "search_attempts"))
            or any(k in job.execution_state for k in ("lookup_proposed", "refresh_dispatched", "refresh_counted"))
            or not recovery.eligible(task.objective, task.options, task.memory)
            or not recovery.eligible(runner.objective, runner.options, runner.memory)
            or task.memory.get("render_probe") or step.observation != observation
            or budget != runner.memory["adaptive_budget"]
            or not blocked(budget, denied_tokens)
            or min(task.options["max_steps"], runner.options["max_steps"]) < budget["max_steps"]
            or min(task.options["max_tokens"], runner.options["max_tokens"], budget["max_tokens"])
            <= task.prompt_tokens + task.completion_tokens
            or not model_call_available(budget, task.model_calls, "synthesize")
            or not model_call_available(budget, task.model_calls + 1, "verify")):
        return None
    pattern = recovery.profile(task.objective, step.observation)
    if not pattern:
        return None
    active = session.scalar(registry._eligible(session, job.owner).where(
        SkillRevision.website_id == job.website_id,
        SkillRevision.skill_id == recovery_registry.stream(job.website_id, origin, pattern),
        SkillRevision.state == "active", SkillRevision.source_job_id != job.id))
    if (not active or active.last_action not in {"approve", "rollback"} or not active.reviewed_at
            or not registry._compatible(active) or active.manifest.get("permission") != recovery.PERMISSION):
        return None
    # Replay the compact scope panel and recheck both live episodes at each boundary.
    material = registry._revalidate(session, active)
    if (not isinstance(material, recovery_registry.Source) or material.origin != origin or material.pattern != pattern
            or min(lease_end, runner.deadline - 5, budget["deadline"] - 5)
            <= time.time() + recovery.BUDGET["wait_ms"] / 1000):
        return None
    binding = digest([field_runtime._binding(job, task), step.observation, budget, denied_tokens])
    return active, step, binding


@dataclass(frozen=True, slots=True)
class Selection:
    version: int
    revision: int
    digest: str
    step_id: int
    binding: str
    lease: bytes = field(repr=False)
    denied_tokens: int | None = None

    @property
    def trigger(self):
        return "calls" if self.denied_tokens is None else "tokens"

    @property
    def decision(self):
        return Decision(decision="OBSERVE", observation="One visible status and no observed field",
                        reason="Recheck a reviewed render pattern once after decision admission was unavailable",
                        confidence=1, expected_result="Check for new rendered evidence")

    @property
    def receipt(self):
        return {"version": self.version, "revision": self.revision, "digest": self.digest}

    def recheck(self, session, job, runner, decision, observation):
        """Fence the executing transition. This stamp never authorizes a later action."""
        try:
            current = _current(session, job, runner, self.step_id, observation, self.denied_tokens)
            if not current:
                return False
            active, step, binding = current
            stamp = lookup_dispatch_stamp(job, self.step_id, job.execution_state.get("refresh_proposed"))
            if (binding != self.binding or not stamp or stamp != lookup_dispatch_stamp(job, self.step_id, self.receipt)
                    or (active.version, active.revision, active.digest) != (self.version, self.revision, self.digest)
                    or sha256(job.lease_token.encode()).digest() != self.lease
                    or decision != self.decision or step.decision != self.decision.model_dump()):
                return False
            job.execution_state = {**job.execution_state, "refresh_dispatched": stamp}
            return True
        except _INVALID:
            return False


def propose(runner, step_id, observation, denied_tokens=None):
    if not settings().memory_enabled or not settings().agent_memory_enabled:
        return None
    try:
        if (runner.memory.get("render_probe") or not blocked(runner.memory["adaptive_budget"], denied_tokens)
                or not recovery.eligible(runner.objective, runner.options, runner.memory)
                or not recovery.profile(runner.objective, observation)):
            return None
        with transaction() as session:
            job = owned_job(session, runner.id, runner.token, write=True)
            if "refresh_proposed" in job.execution_state:
                return None
            current = _current(session, job, runner, step_id, observation, denied_tokens)
            if not current:
                return None
            active, step, binding = current
            if step.decision:
                return None
            selection = Selection(active.version, active.revision, active.digest, step_id, binding,
                                  sha256(runner.token.encode()).digest(), denied_tokens)
            job.execution_state = {**job.execution_state, "refresh_proposed": selection.receipt}
            return selection
    except _INVALID:
        # An unavailable pattern leaves the ordinary model fallback intact.
        return None

