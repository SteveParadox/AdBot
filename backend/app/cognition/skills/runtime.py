"""One read-only proposal per task, before the existing model fallback."""
from dataclasses import dataclass, field
from hashlib import sha256
import time

from ...agent.contracts import Decision
from ...agent.effects import uncertain
from ...agent.publication import commit_fence, lock_controls
from ...agent.research import destination_key
from ...automation import get_policy
from ...config import settings
from ...db import AgentTask, SkillRevision, transaction
from ...jobs import execution_deadline, holds_site, owned_job
from ..memory.service import policy
from . import registry, table_mapping


def _approved(session, job, objective, table, observation, groups):
    cfg = settings()
    control = get_policy(session)
    if (job.job_type != "agent" or job.status != "running" or job.cancel_requested or job.pause_requested
            or control.paused or control.emergency_stop or "agent" in control.disabled
            or job.website_id in control.disabled_websites
            or uncertain(job.execution_state)
            or not cfg.memory_enabled or not cfg.agent_memory_enabled or not table):
        return None
    deadline = execution_deadline(session, job)
    if not holds_site(session, job):
        return None
    task = session.get(AgentTask, job.id)
    if (not task or task.mode != "autonomous" or task.objective != objective
            or not table_mapping.eligible(task.objective, task.options, task.memory)
            # Both snapshots can veto a proposal. An outdated caller cannot
            # restore rejected scopes or a spent classification budget.
            or _current(task.memory, objective, observation, groups) != table
            or task.pending_step_id is not None or not policy(session, job.owner, lock=True).enabled):
        return None
    fields = sorted(table.fields)
    skill_id = registry._hash([job.website_id, fields])
    active = session.scalar(registry._eligible(session, job.owner).where(
        SkillRevision.website_id == job.website_id, SkillRevision.skill_id == skill_id,
        SkillRevision.state == "active", SkillRevision.source_job_id != job.id))
    if (not active or not active.reviewed_at or active.last_action not in {"approve", "rollback"}
            or not registry._compatible(active) or active.manifest.get("permission") != table_mapping.PERMISSION
            or active.manifest["fields"] != fields):
        return None
    registry._revalidate(session, active)
    return active, min(deadline, task.memory.get("adaptive_budget", {}).get("deadline", float("inf")))


def _current(memory, objective, observation, groups):
    cfg = settings()
    if (memory.get("structured_capture") or memory.get("research_partial") or memory.get("answers")
            or memory.get("planning", {}).get("specification", {}).get("constraints")
            or memory.get("verification_feedback") or memory.get("failures")
            or destination_key(observation.get("url", "")) in memory.get("rejected_collection_sources", [])):
        return None
    used = memory.get("enumeration_classification_calls", 0)
    if type(used) is not int or used < 0:
        return None
    remaining = cfg.agent_classification_max_calls - used
    batch = min(40, cfg.agent_classification_batch_rows, max(1, (cfg.ai_max_request_chars - 3500) // 3000))
    return table_mapping.inspect_table(
        objective, observation, groups, limit=min(cfg.agent_collection_max_rows, remaining * batch),
        rejected=memory.get("rejected_collection_scopes", []),
    )


@dataclass(frozen=True, slots=True)
class Proposal:
    version: int
    revision: int
    digest: str
    fingerprint: str
    decision: Decision
    job_id: str
    lease_digest: bytes = field(repr=False)

    def recheck(self, session, job, objective, memory, observation, groups, decision):
        """Repeat checks after any human review and immediately before execution."""
        if (job.id != self.job_id or job.execution_state.get("mapping_proposed") is not True
                or not job.lease_token or sha256(job.lease_token.encode()).digest() != self.lease_digest):
            raise ValueError("The mapping is no longer reserved by the proposing worker")
        table = _current(memory, objective, observation, groups)
        approved = _approved(session, job, objective, table, observation, groups)
        if not approved:
            raise ValueError("The reviewed mapping or its supporting observation has changed")
        active, deadline = approved
        if ((active.version, active.revision, active.digest) != (self.version, self.revision, self.digest)
                or table.fingerprint != self.fingerprint or decision.decision != "CAPTURE_RECORDS"
                or decision.capture != table_mapping.checked_capture(table, groups, active.manifest["mapping"]["identity_field"])
                or deadline <= time.time()):
            raise ValueError("The reviewed mapping or its supporting observation has changed")
        return deadline


def propose(job_id, token, objective, memory, observation, groups):
    """A lease-fenced flag prevents repeated proposals, including after recovery."""
    if not settings().memory_enabled or not settings().agent_memory_enabled:
        return None
    table = _current(memory, objective, observation, groups)
    if not table:
        return None
    with transaction() as session:
        lock_controls(session)
        job = owned_job(session, job_id, token, write=True)
        if job.execution_state.get("mapping_proposed"):
            return None
        try:
            approved = _approved(session, job, objective, table, observation, groups)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            return None  # An incompatible source leaves the ordinary fallback available.
        if not approved:
            return None
        active, deadline = approved
        capture = table_mapping.checked_capture(table, groups, active.manifest["mapping"]["identity_field"])
        if capture is None:
            return None
        scores = active.manifest["mapping"]["evaluation"]
        # Laplace-smoothed fixture success concerns column mapping only.
        confidence = (scores["candidate_correct"] + 1) / (scores["positive"] + 2)
        decision = Decision(decision="CAPTURE_RECORDS", capture=capture,
                            observation="One visible table has the explicitly requested columns",
                            reason="Use the reviewed identity field and check every row against the objective",
                            expected_result="Unverified candidate rows for classification and verification",
                            confidence=confidence)
        job.execution_state = {**job.execution_state, "mapping_proposed": True}
        commit_fence(session, deadline)
        return Proposal(active.version, active.revision, active.digest, table.fingerprint, decision,
                        job.id, sha256(token.encode()).digest())
