"""Admit one current, literal citation into the existing verification path."""
from dataclasses import dataclass, field
from hashlib import sha256
import time

from ...agent.effects import uncertain
from ...agent.review_protocol import digest
from ...automation import get_policy
from ...config import settings
from ...db import AgentStep, AgentTask, SkillRevision, transaction
from ...jobs import claim_deadline, owned_job
from ..memory.service import policy
from . import field_lookup as lookup, field_registry, registry
from .contracts import lookup_dispatch_stamp


ORIGIN = "reviewed_field_skill"
_INVALID = (AttributeError, KeyError, TypeError, ValueError, IndexError, StopIteration)


def _binding(job, task):
    return digest([job.id, job.owner, job.website_id, job.snapshot, task.job_id, task.objective, task.options, task.mode])


def current_scope(session, job, runner, step_id, *, status):
    """Read under the delivery's write lock. Never load a source before controls pass."""
    task = session.get(AgentTask, job.id)
    control = get_policy(session)
    if (not settings().memory_enabled or not settings().agent_memory_enabled or job.status != "running"
            or job.job_type != "agent" or job.cancel_requested or job.pause_requested or uncertain(job.execution_state)
            or job.owner != runner.memory_owner or job.website_id != runner.memory_namespace
            or job.id != runner.id or job.lease_token != runner.token or job.snapshot != runner.snapshot
            or control.paused or control.emergency_stop or "agent" in control.disabled
            or job.website_id in control.disabled_websites or task is None or task.objective != runner.objective
            or task.mode != runner.mode or not lookup.eligible(runner.objective, runner.options, runner.memory)
            or task.memory["adaptive_budget"]["deadline"] <= time.time()):
        return None
    step = session.get(AgentStep, step_id)
    if not step or step.job_id != job.id or step.number != 1 or step.status != status:
        return None
    evidence = task.memory.get("evidence", [])
    if runner.memory.get("evidence") != evidence:
        return None
    origin = field_registry.scope(session, job, task, step.observation["url"])
    deadline = claim_deadline(session, job, runner.token)
    if deadline is None or not policy(session, job.owner, lock=True).enabled:
        return None
    return task, step, origin, deadline


def _current(session, job, runner, step_id, expected, *, status, prior=None):
    scope = current_scope(session, job, runner, step_id, status=status)
    if not scope:
        return None
    task, step, origin, deadline = scope
    evidence = task.memory.get("evidence", [])
    active = session.scalar(registry._eligible(session, job.owner).where(
        SkillRevision.website_id == job.website_id,
        SkillRevision.skill_id == field_registry.stream(job.website_id, expected.label),
        SkillRevision.state == "active", SkillRevision.source_job_id != job.id))
    if (not active or active.last_action not in {"approve", "rollback"} or not active.reviewed_at
            or not registry._compatible(active) or active.manifest.get("permission") != lookup.PERMISSION
            or active.manifest["origin_digest"] != origin):
        return None
    shape = lookup.Format(**active.manifest["lookup"])
    reading = lookup.select(active.manifest["fields"][0], shape, task.objective, step.observation, evidence, step_id)
    if reading != expected:
        return None
    if prior is None:
        material = registry._revalidate(session, active)
    else:
        # The pinned in-process selection already replayed this exact panel.
        # Rebuild and verify the live source again at both later boundaries.
        # A persisted job marker alone can never substitute for a replay.
        if (active.version, active.revision, active.digest) != (prior.version, prior.revision, prior.digest):
            return None
        source, record, episode = registry._version_source(session, active)
        registry._check_episode(session, source, record, episode)
        material = field_registry.source(session, source, record)
        plan, _ = field_registry.plan(source, episode, material, active.version)
        if plan.content_digest() != active.manifest["validation"]["plan_digest"]:
            return None
        deadline = min(deadline, episode.expires_at)
        if episode.valid_until is not None:
            deadline = min(deadline, episode.valid_until)
    if (not isinstance(material, field_registry.Source) or material.reading.context != reading.context
            or min(deadline, task.memory["adaptive_budget"]["deadline"]) <= time.time()):
        return None
    return active, reading, step, _binding(job, task)


@dataclass(frozen=True, slots=True)
class Selection:
    version: int
    revision: int
    digest: str
    index: int
    step_id: int
    reading: lookup.Reading
    binding: str
    lease: bytes = field(repr=False)

    @property
    def receipt(self):
        return {"version": self.version, "revision": self.revision, "digest": self.digest}

    def recheck(self, session, job, runner, *, publish=False, decision=None, observation=None):
        """Consume one dispatch after revalidation, or reconfirm it at publication."""
        try:
            current = _current(session, job, runner, self.step_id, self.reading,
                               status="succeeded" if publish else "observed", prior=self)
            if current is None:
                return False
            _, reading, step, binding = current
            stamp = lookup_dispatch_stamp(job, step.id, job.execution_state.get("lookup_proposed"))
            if (binding != self.binding or not stamp or stamp != lookup_dispatch_stamp(job, step.id, self.receipt)
                    or sha256(job.lease_token.encode()).digest() != self.lease):
                return False
            row = next(e for e in runner.memory["evidence"] if e["id"] == reading.reference)
            claims = [{"text": row["quote"], "evidence_ids": [reading.reference]}]
            if step.decision.get("decision") != "COMPLETE" or step.decision.get("claims") != claims:
                return False
            if publish:
                return job.execution_state.get("lookup_dispatched") == stamp and all(
                    obj.get("claims") == claims and obj.get("decision_origin") == ORIGIN
                    and type(obj.get("lookup_version")) is int and obj["lookup_version"] == self.version
                    for obj in (step.outcome, runner.verified_result))
            if ("lookup_dispatched" in job.execution_state or decision.model_dump() != step.decision
                    or lookup.read(runner.objective, observation, runner.memory["evidence"], self.step_id) != reading):
                return False
            # Written in the same transaction as the executing transition.
            # A later verifier failure replaces the step outcome.
            job.execution_state = {**job.execution_state, "lookup_dispatched": stamp}
            return True
        except _INVALID:
            return False


def propose(runner, observation, excerpts):
    """Reserve a single proposal per job, even across retries or worker loss."""
    if not settings().memory_enabled or not settings().agent_memory_enabled or not excerpts:
        return None
    try:
        step_id = excerpts[0]["step_id"]
        value = lookup.read(runner.objective, observation, runner.memory["evidence"], step_id)
        if not value or value.context is None:
            return None
        choices = [i for i, row in enumerate(excerpts, 1) if row["id"] == value.reference
                   and row in runner.memory["evidence"]]
        if len(choices) != 1:
            return None
        with transaction() as session:
            job = owned_job(session, runner.id, runner.token, write=True)
            if "lookup_proposed" in job.execution_state:
                return None
            current = _current(session, job, runner, step_id, value, status="observed")
            if not current:
                return None
            active, reading, _, binding = current
            selection = Selection(active.version, active.revision, active.digest, choices[0], step_id, reading,
                                  binding, sha256(runner.token.encode()).digest())
            job.execution_state = {**job.execution_state, "lookup_proposed": selection.receipt}
            return selection
    except _INVALID:
        # Before admission only, incompatible records fall back to ordinary synthesis.
        return None
