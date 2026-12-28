"""Review one reusable investigation tactic under the existing skill and memory policies.

The source must be a completed, unguided census. Its episode carries only
aggregates. Using a tactic requires the same operator, site, policy revision
and current verification code, followed by *new* evidence in the new task.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time

from sqlalchemy import select

from ...agent.adaptive import learning, samples, transfer
from ...agent.adaptive.logic import fingerprint
from ...agent.adaptive.reasoning import REVISION as ASSESSMENT
from ...config import settings
from ...db import AgentStep, Job, MemoryEntry, SkillRevision
from ..memory.schemas import NativeEpisode, episode_bound
from ..memory.service import best_effort, ingest, policy
from .contracts import SkillCandidate, SkillOperation, SkillValidation, eligible_for_review

MIN_RECORDS = 3 * transfer.MIN_ANCHORS
MAX_RECORDS = 32
MAX_SUGGESTIONS = transfer.MAX_SUGGESTIONS
RETENTION_DAYS = 7
ENGINE = transfer.REVISION
CAP = dict(source_records=MAX_RECORDS, suggestions=MAX_SUGGESTIONS, added_reads=0, model_calls=0)
OPERATIONS = (SkillOperation.PROPOSE_READ_ORDER,)
MONITOR = "reading_comparison"
BROKEN = (AttributeError, ArithmeticError, KeyError, StopIteration, IndexError, TypeError, ValueError)


def enabled(cfg):
    return bool(
        cfg.adaptive_intelligence and cfg.adaptive_learning and cfg.adaptive_experience
        and cfg.memory_enabled and cfg.agent_memory_enabled
    )


def consent(p, job, task, role):
    scope = [role, ENGINE, p.revision]
    return (
        enabled(settings()) and p.owner == job.owner and p.enabled and job.job_type == "agent"
        and task.job_id == job.id and task.options.get("adaptive") is True
        and task.options.get("adaptive_learning") is True and task.options.get("learning_revision") == learning.REVISION
        and task.options.get("memory_enabled") is False and task.options.get("adaptive_experience") == role
        and task.options.get("experience_scope") == scope and job.snapshot.get("experience_scope") == scope
    )


def stream(site, structure):
    return fingerprint([site, ENGINE, structure, ASSESSMENT, samples.VERIFIER])


@dataclass(frozen=True, slots=True)
class Source:
    report: transfer.Study
    delivery: str
    wall_ms: int


def _identity(db, job, task, p):
    """Bind both versions of the read policy and the recorded, published state."""
    from ...agent.adaptive.delivery import project

    state = job.execution_state
    if (
        not consent(p, job, task, "record") or job.status != "completed" or job.cancel_requested
        or task.model_calls or task.options.get("adaptive_advice") or job.retry_count
        or not MIN_RECORDS + 1 <= job.pages_visited <= MAX_RECORDS + 1
        or state["observed_steps"] != job.pages_visited or not job.started_at
        or not job.created_at <= job.started_at <= job.completed_at <= time.time()
        or job.completed_at > task.memory["adaptive_budget"]["deadline"]
    ):
        raise ValueError("An uninterrupted verified direct inventory is required")
    issued = state["objective_outcome"]
    _, _, current = project(job, task, issued)
    if current["outcome"] != "verified_complete" or issued != current:
        raise ValueError("The inventory is no longer verified")
    return issued["delivery_digest"], round(1000 * (job.completed_at - job.started_at))


def _source(db, job, task, p):
    from ...agent.adaptive.contract import validate_scope
    from ...agent.adaptive.inventory import Sheet
    from ...agent.adaptive.priority import _context

    delivery, wall_ms = _identity(db, job, task, p)
    spec = validate_scope(task.memory, job, task)
    scope = _context(job, spec.identity)
    filters = samples.requirements(spec)
    records = task.memory["directory"]["records"]
    if (
        not spec.exhaustive or not filters or len(records) + 1 != job.pages_visited
        or not task.memory["directory"]["terminal"]
    ):
        raise ValueError("Require a complete census of individually measured records")
    steps = db.scalars(
        select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number).limit(MAX_RECORDS + 2)
    ).all()
    if len(steps) != len(records) + 1 or any(s.status != "succeeded" for s in steps):
        raise ValueError("Every source read must have completed")
    index, *details = [Sheet.from_step(s.id, s.observation, spec.identity) for s in steps]
    pairs = []
    # An exact, exhaustive direct-order census is its own nonadaptive control.
    now = details[-1].at
    for row, detail in zip(index.read["rows"], details, strict=True):
        (field,) = detail.read["rows"]
        name = row["name"]
        parts = ((index, row), (detail, field))
        card = samples.summary(name, parts)
        proof = card and samples.observation(scope, spec, filters, card, parts, records[name], now)
        if not proof:
            raise ValueError("A read lacks independent numeric evidence")
        pairs.append((card, proof))
    return Source(transfer.compare(scope, spec, pairs, now=now), delivery, wall_ms)


def _episode(job, material):
    report = material.report.report()
    properties = {
        MONITOR: ENGINE,
        "outcome": "verified",
        "worker_receipt": "confirmed",
        "wall_ms": str(material.wall_ms),
        "source_digest": material.delivery,
        **{k: str(v) for k, v in report.items()},
    }
    outcome = "improved" if report["useful"] else "did not consistently improve"
    return NativeEpisode(
        namespace=job.website_id, source_job_id=job.id, properties=properties, ttl_days=RETENTION_DAYS,
        provenance=[{"type": "observation", "reference": f"task:{job.id}"}],
        content=(
            f"On {report['records']} verified reads, prioritizing similar records {outcome} early coverage "
            f"({report['guided']} compared to {report['direct']} in {report['examined']} replay positions)."
        ),
        importance=0.6,
    )


def capture(db, job, task):
    """Called inside terminal publication, after independent SQL verification."""
    from . import registry

    if not enabled(settings()) or task.options.get("adaptive_experience") != "record":
        return
    try:
        p = policy(db, job.owner, lock=True)
        if not consent(p, job, task, "record") or not MIN_RECORDS + 1 <= job.pages_visited <= MAX_RECORDS + 1:
            return
        material = _source(db, job, task, p)
        episode = ingest(db, job.owner, _episode(job, material), trusted=True)
        # Keep adverse experience even when it can never become a candidate.
        if episode and material.report.useful:
            if best_effort(registry._insert, db, p, job, task, episode, material):
                return "proposed"
        if episode:
            if material.report.worse or material.report.later_hits:
                # Leave the audit trail intact. A subsequent proposal
                # must demonstrate the approach again and be reviewed.
                key = stream(job.website_id, material.report.structure)
                for row in db.scalars(select(SkillRevision).where(
                    SkillRevision.owner == job.owner, SkillRevision.website_id == job.website_id,
                    SkillRevision.skill_id == key, SkillRevision.state != "retired",
                )):
                    if row.state == "active":
                        row.state = "superseded"
                    row.last_action = "adverse_replay"
                    row.revision += 1
            return "episode"
    except BROKEN as exc:
        raise ValueError("No usable ordering comparison") from exc


def _checked_episode(episode, job, material):
    expected = _episode(job, material)
    now = time.time()
    if (
        episode.namespace != job.website_id or episode.owner != job.owner or episode.source_job_id != job.id
        or episode.content != expected.content or episode.properties != expected.properties
        or not episode_bound(episode.provenance, job.id) or episode.usefulness < 0
        or episode.state != "active" or episode.revision != 1 or episode.category != "episodic"
        or episode.kind != "observation" or episode.access != "workspace"
        or not job.completed_at <= episode.valid_from <= episode.created_at <= now < episode.expires_at
        or now >= episode.created_at + RETENTION_DAYS * 86400
        or episode.valid_until is not None and now >= episode.valid_until
    ):
        raise ValueError("Stale or adverse source")


def _build(owner, site, job_id, episode_id, material, version):
    proof = (material.delivery,)
    # The replay checks an ordering hypothesis against one observed inventory.
    # It is neither an independent generalization score nor a qualification test.
    body = dict(
        engine=ENGINE, verifier=samples.VERIFIER, reader=ASSESSMENT,
        fields=[], permission="prioritize_observed_links", capability="reading_order",
        operations=[op.value for op in OPERATIONS], budget=CAP, site=site, episode=episode_id,
        ordering={**material.report.report(), "wall_ms": material.wall_ms},
    )
    key = stream(site, material.report.structure)
    plan = SkillCandidate(key, version, owner, json.dumps(body, sort_keys=True), job_id, proof, OPERATIONS)
    checks = SkillValidation(
        key, version, material.report.examined, 0, True, owner, plan.content_digest()
    )
    if not material.report.useful or not eligible_for_review(plan, checks):
        raise ValueError("The tactic failed to improve early yield in replay")
    return plan, {**body, "evidence_ids": list(proof), "fixture_count": checks.fixture_count, "failed_fixtures": 0}


def candidate(job, episode, material, version):
    _checked_episode(episode, job, material)
    return _build(job.owner, job.website_id, job.id, episode.id, material, version)


def _stored(row):
    if row.last_action == "adverse_replay":
        raise ValueError("Newer verified experience contradicted the ordering")
    data = dict(row.manifest["ordering"])
    wall_ms = data.pop("wall_ms")
    useful = data.pop("useful")
    (reference,) = row.manifest["evidence_ids"]
    shape = data.pop("structure")
    if (
        useful is not True or not all(re.fullmatch("[a-f0-9]{64}", s) for s in (reference, shape))
        or any(type(n) is not int or not 0 <= n <= MAX_RECORDS for n in data.values())
        or type(wall_ms) is not int or wall_ms < 0 or not MIN_RECORDS <= data["records"]
    ):
        raise ValueError("Malformed reading strategy")
    study = transfer.Study(shape, **data)
    material = Source(study, reference, wall_ms)
    plan, body = _build(row.owner, row.website_id, row.source_job_id, row.episode_id, material, row.version)
    if (
        row.digest != plan.content_digest() or row.skill_id != plan.skill_id
        or fingerprint(body) != fingerprint(row.manifest)
    ):
        raise ValueError("The ordering study or its implementation changed")
    return material


def compatible(row):
    try:
        _stored(row)
        return True
    except BROKEN:
        return False


def validate(db, row, *, repeat):
    """Replay the source experiment for each approval or rollback.

    A read requires an unchanged, still eligible episode and exact SQL
    delivery, even if the suggested review order is unchanged.
    """
    from . import registry

    try:
        p = policy(db, row.owner)
        material = _stored(row)
        source = db.execute(registry._source(row.owner).where(
            Job.id == row.source_job_id, MemoryEntry.id == row.episode_id, Job.website_id == row.website_id
        )).first()
        if not source:
            raise ValueError("No longer eligible")
        job, task, episode = source
        _checked_episode(episode, job, material)
        if repeat:
            if _source(db, job, task, p) != material:
                raise ValueError("Source replay changed")
        elif _identity(db, job, task, p) != (material.delivery, material.wall_ms):
            raise ValueError("Verification changed")
        _checked_episode(episode, job, material)
        return material
    except BROKEN as exc:
        raise ValueError("Revalidate the source before reuse") from exc


def active(db, job, task, structure, *, lock=False):
    """Caller must separately check its worker lease, permissions and current evidence."""
    if not structure or not enabled(settings()):
        return None
    p = policy(db, job.owner, lock=lock)
    if not consent(p, job, task, "consult") or job.status != "running" or job.pause_requested or job.cancel_requested:
        return None
    row = db.scalar(select(SkillRevision).where(
        SkillRevision.owner == job.owner, SkillRevision.website_id == job.website_id,
        SkillRevision.state == "active", SkillRevision.skill_id == stream(job.website_id, structure),
        SkillRevision.source_job_id != job.id,
    ).execution_options(populate_existing=True))
    if not row or row.last_action not in {"approve", "rollback"} or not row.reviewed_at or row.reviewed_at > time.time():
        return None
    try:
        reviewed = validate(db, row, repeat=False)
    except ValueError:
        return None
    if reviewed.report.structure != structure:
        return None
    return row
