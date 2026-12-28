"""Governed promotion of verified reports and optional read-only mapping proposals."""
import hashlib
import json
import time
from dataclasses import replace

from fastapi import HTTPException
from sqlalchemy import case, func, select, update

from ...config import settings
from ...db import AgentStep, AgentTask, Job, MemoryEntry, MemoryTombstone, SkillRevision, Website
from ..memory.integration import terminal_receipt_allows_learning
from ..memory.schemas import episode_bound
from ..memory.service import enforce_quota, policy, safe
from . import field_registry, identity, recovery_registry, table_mapping, validation as transfer
from .contracts import SkillCandidate, SkillOperation, eligible_for_review, lookup_dispatch_stamp
from .fixtures import MAPPING_NEGATIVE, MAPPING_POSITIVE, PROJECTION_CASES, validate_mapping, validate_projection
from .projection import ENGINE, MAX_BYTES, MAX_COLUMNS, MAX_REFERENCES, MAX_ROWS, OPERATIONS, field_names, project

MAX_VERSIONS = 128
BUDGET = {"rows": MAX_ROWS, "columns": MAX_COLUMNS, "references": MAX_REFERENCES, "bytes": MAX_BYTES}
MAPPING_OPERATIONS = (SkillOperation.PROPOSE_TABLE_MAPPING, *OPERATIONS)
REVIEW_OPERATIONS = (*MAPPING_OPERATIONS, SkillOperation.AUDIT_IDENTITIES)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _enabled(session, owner, lock=False):
    p = policy(session, owner, lock=lock)
    if not settings().memory_enabled or not settings().agent_memory_enabled or not p.enabled:
        raise HTTPException(409, "Workspace memory and agent memory must be enabled")
    return p


def _source(owner):
    now = time.time()
    return select(Job, AgentTask, MemoryEntry).join(AgentTask, AgentTask.job_id == Job.id).join(
        MemoryEntry, MemoryEntry.source_job_id == Job.id).where(
        Job.owner == owner, Job.job_type == "agent", Job.status == "completed",
        Job.website_id.in_(select(Website.id).where(Website.owner == owner)),
        Job.cancel_requested.is_(False), Job.website_id == MemoryEntry.namespace,
        MemoryEntry.owner == owner, MemoryEntry.category == "episodic", MemoryEntry.kind == "observation",
        MemoryEntry.state == "active", MemoryEntry.access == "workspace", MemoryEntry.expires_at > now,
        MemoryEntry.task_id.is_(None), MemoryEntry.agent_id == "", MemoryEntry.conversation_id.is_(None),
        MemoryEntry.valid_from <= now, MemoryEntry.valid_until.is_(None) | (MemoryEntry.valid_until > now))


def _eligible(session, owner):
    # One source per version, never authorized by a caller-supplied workspace.
    sources = _source(owner).with_only_columns(MemoryEntry.id, MemoryEntry.source_job_id, MemoryEntry.namespace).subquery()
    return select(SkillRevision).join(sources, (sources.c.id == SkillRevision.episode_id)
        & (sources.c.source_job_id == SkillRevision.source_job_id)
        & (sources.c.namespace == SkillRevision.website_id)).where(SkillRevision.owner == owner)


def _check_episode(session, job, task, episode):
    if (episode.source_job_id != job.id or not episode_bound(episode.provenance, job.id)
            or not isinstance(episode.properties, dict)):
        raise ValueError("Missing or contradictory source episode")
    if (not terminal_receipt_allows_learning(session, job, task) or episode.usefulness < 0
            or episode.properties.get("outcome") in {"partial", "failed"}):
        raise ValueError("Source requires current verification or feedback review")
    if ("objective_outcome" in job.execution_state or episode.properties.get("worker_receipt") == "confirmed") and (
            "objective_outcome" not in job.execution_state or not (task.memory or {}).get("completion_digest")
            or episode.properties.get("worker_receipt") != "confirmed"
            or episode.properties.get("outcome") != "verified"):
        raise ValueError("Current worker receipt missing")


def _candidate(session, job, task, episode, report, version, *, existing=None):
    from . import ordering

    if isinstance(report, ordering.Source):
        return ordering.candidate(job, episode, report, version)
    _check_episode(session, job, task, episode)
    if isinstance(report, field_registry.Source):
        return field_registry.candidate(job, episode, report, version, existing=existing)
    if isinstance(report, recovery_registry.Source):
        return recovery_registry.candidate(session, job, task, episode, report, version, existing=existing)
    fields = report.columns
    safe(fields)
    references = sorted({ref for row in report.rows for ref in row.evidence_ids})
    observations = {item["id"]: [item["step_id"], item["url"], item["quote"]]
                    for item in task.result["evidence"] if item["id"] in references}
    manifest = {"fields": fields, "engine": ENGINE,
                "budget": BUDGET, "permission": "verified_output_only", "capability": "structured_records",
                "source_digest": _hash([report.model_dump(), observations]), "episode": episode.id, "site": job.website_id}
    # A saved approval cannot acquire even a new report operation. Existing
    # entries must still pass the current independent safety checks.
    modern = existing is None or "validation" in existing
    include_mapping = existing is None or "mapping" in existing
    operations, additional = OPERATIONS, 0
    learned_key = None
    if (include_mapping and episode.properties.get("outcome") == "verified"
            and episode.properties.get("worker_receipt") == "confirmed"):
        try:
            mapping = table_mapping.learn(session, task)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, StopIteration):
            # Incomplete historical captures can still provide verified output
            # reports. They can never be revalidated as an approved mapper.
            mapping = None
        if mapping:
            evaluation = validate_mapping(tuple(fields), mapping["identity_field"], mapping["trace_digest"])
            manifest.update(mapping={**mapping, "evaluation": evaluation}, permission=table_mapping.PERMISSION)
            learned_key = mapping["identity_field"]
            operations = REVIEW_OPERATIONS if modern else MAPPING_OPERATIONS
            additional = evaluation["positive"] + evaluation["negative"]
    manifest["operations"] = [op.value for op in operations]
    candidate = SkillCandidate(_hash([job.website_id, fields]), version, job.owner,
                               json.dumps(manifest, sort_keys=True), job.id, tuple(references), operations)
    validation = validate_projection(candidate, tuple(fields))
    if not eligible_for_review(candidate, validation):
        raise ValueError("Skill fixtures failed")
    # Freeze the recipe before sampling. The plan builder never sees the
    # transfer inputs, expected answers or scorer. Bind the resulting receipt
    # into a second digest that the human actually approves.
    plan_digest = candidate.content_digest()
    panel = None
    if existing is not None:
        panel = existing["validation"]["panel_id"] if modern else plan_digest[:32]
    receipt = transfer.evaluate(plan_digest, tuple(fields), learned_key, audit=modern, panel_id=panel)
    if modern:
        manifest["validation"] = receipt
        candidate = replace(candidate, objective=json.dumps(manifest, sort_keys=True))
    # Owner writes are serialized, but expiry advances while replay runs.
    now = time.time()
    if not episode.valid_from <= now < episode.expires_at or (
            episode.valid_until is not None and now >= episode.valid_until):
        raise ValueError("Source expired during validation")
    return candidate, {**manifest, "evidence_ids": references, "fixture_count": validation.fixture_count + additional,
                       "failed_fixtures": validation.failed_fixtures}


def _compatible(row):
    m = row.manifest
    if not isinstance(m, dict):
        return False
    if "ordering" in m:
        from . import ordering

        return ordering.compatible(row)
    if "recovery" in m:
        return recovery_registry.compatible(row)
    if "lookup" in m:
        return field_registry.compatible(row)
    mapper = "mapping" in m
    if "validation" in m and not transfer.compatible(m["validation"], mapper=mapper):
        return False
    operations = (REVIEW_OPERATIONS if "validation" in m else MAPPING_OPERATIONS) if mapper else OPERATIONS
    if mapper and (not isinstance(m["mapping"], dict) or m["mapping"].get("strategy") != table_mapping.STRATEGY):
        return False
    # Check the digest before displaying scores. The more expensive source
    # reconstruction and fixture replay still happen at approval and reuse.
    count = len(PROJECTION_CASES) + (len(MAPPING_POSITIVE) + len(MAPPING_NEGATIVE) if mapper else 0)
    try:
        bound = {key: value for key, value in m.items()
                 if key not in {"evidence_ids", "fixture_count", "failed_fixtures"}}
        candidate = SkillCandidate(row.skill_id, row.version, row.owner, json.dumps(bound, sort_keys=True),
                                   row.source_job_id, tuple(m["evidence_ids"]), operations)
        if (row.digest != candidate.content_digest() or m["fixture_count"] != count
                or row.website_id != m["site"] or row.episode_id != m["episode"]
                or row.skill_id != _hash([row.website_id, m["fields"]])):
            return False
    except (KeyError, ValueError, TypeError):
        return False
    return (m.get("engine") == ENGINE and m.get("operations") == [op.value for op in operations]
            and m.get("budget") == BUDGET
            and m.get("permission") == (table_mapping.PERMISSION if mapper else "verified_output_only")
            and m.get("capability") == "structured_records" and m.get("failed_fixtures") == 0)


def _projection(task):
    """Cross-check the field mapping against the worker's durable capture.

    A matching quote alone can be ambiguous about column order, or could
    simply be a heading. Require a distinct checkpoint record per output.
    """
    from collections import Counter
    from ...agent.claim_review import publishable
    fields = field_names(task.result)
    report = project(task.result, fields)
    if not publishable(task.result, task.memory, assisted_projection=task.mode == "assisted"):
        raise ValueError("Current source verification is required")
    recorded = (task.memory.get("structured_capture") or {}).get("records")
    if not isinstance(recorded, dict) or len(recorded) > settings().agent_collection_max_rows:
        raise ValueError("No compatible capture checkpoint")

    def identity(row):
        return _hash([row.get("step_id"), row.get("source_url"), row.get("fields")])

    available = Counter(identity(row) for row in recorded.values()
                        if isinstance(row, dict) and row.get("classification", "match") == "match")
    if not Counter(map(identity, task.result["structured_records"])) <= available:
        raise ValueError("Output differs from the worker capture")
    # In particular, a fallback to output-only projection must not launder
    # instruction-bearing data that the read-only mapper would have refused.
    references = {key for row in report.rows for key in row.evidence_ids}
    for item in task.result["evidence"]:
        if item["id"] in references:
            safe(item["quote"])
    return report


def _material(session, job, task, *, existing=None, finalizing=False):
    if not isinstance(task.result, dict):
        raise ValueError("Missing source result")
    if task.result.get("structured_records"):
        return _projection(task)
    try:
        if job.execution_state.get("observed_steps") == 2:
            return recovery_registry.source(session, job, task, required_peer=(existing or {}).get("peer_key"),
                                            finalizing=finalizing)
        return field_registry.source(session, job, task)
    except (KeyError, TypeError, AttributeError, IndexError, StopIteration) as exc:
        raise ValueError("Incomplete lookup source") from exc


def _version_source(session, row):
    source = session.execute(_source(row.owner).where(Job.id == row.source_job_id,
                                                        MemoryEntry.id == row.episode_id)).first()
    if (not source or not isinstance(source.AgentTask.options, dict)
            or source.AgentTask.options.get("memory_enabled") is not True):
        raise ValueError("Source no longer eligible")
    return source


def _revalidate(session, row):
    if "ordering" in row.manifest:
        from . import ordering

        return ordering.validate(session, row, repeat=True)
    job, task, episode = _version_source(session, row)
    report = _material(session, job, task, existing=row.manifest)
    # Preserve the permission of legacy approvals, even if the historical
    # worker trace would now qualify for a new type of reviewed proposal.
    candidate, manifest = _candidate(session, job, task, episode, report, row.version, existing=row.manifest)
    if candidate.content_digest() != row.digest or manifest != row.manifest or candidate.skill_id != row.skill_id:
        raise ValueError("Skill version or source changed")
    return report


def _insert(session, p, job, task, episode, report):
    if session.scalar(select(func.count()).select_from(SkillRevision).where(SkillRevision.owner == job.owner)) >= MAX_VERSIONS:
        raise ValueError("Registry capacity reached")
    p.skill_sequence += 1
    candidate, manifest = _candidate(session, job, task, episode, report, p.skill_sequence)
    row = SkillRevision(owner=job.owner, website_id=job.website_id, source_job_id=job.id, episode_id=episode.id,
                        skill_id=candidate.skill_id, version=candidate.version, digest=candidate.content_digest(),
                        manifest=manifest, size_bytes=len(json.dumps(manifest).encode()) + 512)
    session.add(row)
    enforce_quota(session, job.owner)
    return row


def suggest(session, owner, job_id):
    p = _enabled(session, owner, lock=True)
    source = session.execute(_source(owner).where(Job.id == job_id)).first()
    if not source or source.AgentTask.options.get("memory_enabled") is not True:
        raise HTTPException(404, "Eligible verified task not found")
    job, task, episode = source
    existing = session.scalar(_eligible(session, owner).where(SkillRevision.source_job_id == job_id))
    if existing:
        return existing
    return _insert(session, p, job, task, episode, _material(session, job, task))


def on_verified_lookup(session, job, task, episode):
    """Suggest once per site and field. Reuse can count, never teach itself."""
    p = _enabled(session, job.owner, lock=True)
    if (job.status != "completed" or job.cancel_requested or task.options.get("memory_enabled") is not True
            or episode.source_job_id != job.id or episode.owner != job.owner or episode.namespace != job.website_id):
        return
    _check_episode(session, job, task, episode)
    refresh = "refresh_proposed" in job.execution_state
    tag = "refresh" if refresh else "lookup"
    if tag + "_proposed" in job.execution_state:
        prior = job.execution_state[tag + "_proposed"]
        origin = "reviewed_render_skill" if refresh else "reviewed_field_skill"
        if isinstance(prior, dict) and episode.properties.get("strategy") == origin:
            # Read fresh state under the existing owner lock. Duplicate
            # ingestion can return an already retained episode.
            state = session.scalar(select(Job.execution_state).where(
                Job.id == job.id, Job.owner == job.owner, Job.website_id == job.website_id, Job.status == "completed"))
            if (not state or tag + "_counted" in state or state != job.execution_state
                    or episode.properties.get(tag + "_version") != str(prior.get("version"))):
                return
            step_id = session.scalar(select(AgentStep.id).where(
                AgentStep.job_id == job.id, AgentStep.number == 1, AgentStep.status == "succeeded"))
            stamp = lookup_dispatch_stamp(job, step_id, prior)
            if not stamp or stamp != state.get(tag + "_dispatched"):
                return
            current = session.scalar(_eligible(session, job.owner).where(
                SkillRevision.website_id == job.website_id, SkillRevision.state == "active",
                SkillRevision.digest == prior.get("digest"), SkillRevision.revision == prior.get("revision"),
                SkillRevision.version == prior.get("version")))
            if current and _compatible(current) and ("recovery" if refresh else "lookup") in current.manifest:
                current.uses += 1
                job.execution_state = {**state, tag + "_counted": stamp}
        return
    try:
        material = _material(session, job, task, finalizing=True)
    except ValueError:
        return  # General research answers need not have a reusable field.
    if isinstance(material, field_registry.Source):
        key = field_registry.stream(job.website_id, material.reading.label)
    elif isinstance(material, recovery_registry.Source):
        key = recovery_registry.stream(job.website_id, material.origin, material.pattern)
    else:
        return
    if not session.scalar(_eligible(session, job.owner).where(SkillRevision.skill_id == key).limit(1)):
        _insert(session, p, job, task, episode, material)


def on_verified_capture(session, job, task, episode):
    """Called from the fenced worker's success transaction, after verification.

    No skill can alter claims, task status, artifacts, permissions or checkpoints.
    """
    p = _enabled(session, job.owner, lock=True)
    if (job.status != "completed" or job.cancel_requested or task.options.get("memory_enabled") is not True
            or episode.source_job_id != job.id or episode.owner != job.owner or episode.namespace != job.website_id):
        return
    _check_episode(session, job, task, episode)
    fields = field_names(task.result)
    skill_id = _hash([job.website_id, fields])
    query = _eligible(session, job.owner).where(SkillRevision.skill_id == skill_id)
    active = session.scalar(query.where(SkillRevision.state == "active"))
    if not active:
        # Retirement never causes automatic resubmission.
        if not session.scalar(query.limit(1)):
            _insert(session, p, job, task, episode, _projection(task))
        return
    if (active.source_job_id == job.id or not _compatible(active) or not active.reviewed_at
            or active.last_action not in {"approve", "rollback"} or task.result.get("skill_report")):
        return
    _revalidate(session, active)
    if tuple(active.manifest["fields"]) != fields:
        raise ValueError("Approved schema mismatch")
    report = _projection(task)
    presentation = report.model_dump()
    if SkillOperation.AUDIT_IDENTITIES.value in active.manifest["operations"]:
        presentation = identity.attach(report, active.manifest["mapping"]["identity_field"])
    active.uses += 1
    task.result = {**task.result, "skill_report": {
        "skill_id": active.skill_id, "version": active.version, **presentation}}


def public(row, *, adverse=False):
    data = {key: getattr(row, key) for key in (
        "id", "skill_id", "version", "revision", "digest", "state", "created_at", "last_action",
        "reviewed_at", "website_id", "source_job_id", "uses")}
    if not _compatible(row):
        if row.last_action == "adverse_replay":
            data["unavailable_reason"] = "adverse_replay"
        return {**data, "compatible": False, "engine": "unavailable", "operations": [], "fields": [],
                "permission": "none", "capability": "none", "budget": {}, "fixture_count": 0,
                "failed_fixtures": 0, "evidence_ids": []}
    if "validation" in row.manifest:
        data["validation"] = {key: row.manifest["validation"][key] for key in transfer.PUBLIC}
    if "mapping" in row.manifest:
        data["mapping"] = {key: row.manifest["mapping"][key] for key in (
            "strategy", "identity_field", "row_limit", "proposal_limit", "evaluation")}
    if "lookup" in row.manifest:
        data["lookup"] = dict(row.manifest["lookup"])
    if "recovery" in row.manifest:
        data["recovery"] = {key: row.manifest["recovery"][key] for key in ("control", "busy")}
    if "ordering" in row.manifest:
        data["ordering"] = {k: v for k, v in row.manifest["ordering"].items() if k != "structure"}
    if adverse:
        data["unavailable_reason"] = "negative_source_feedback"
    return {**data, "compatible": not adverse, **{k: row.manifest[k] for k in (
        "engine", "fields", "operations", "permission", "capability", "budget", "fixture_count",
        "failed_fixtures", "evidence_ids")}}


def presented(session, owner, rows):
    """Reflect the live feedback gate in discovery and mutation responses."""
    if not rows:
        return []
    rejected = set(session.scalars(select(MemoryEntry.id).where(
        MemoryEntry.owner == owner, MemoryEntry.id.in_([row.episode_id for row in rows]),
        MemoryEntry.usefulness < 0)))
    items = [public(row, adverse=row.episode_id in rejected) for row in rows]
    strategies = [item for item in items if item["compatible"] and "ordering" in item]
    if strategies:
        from . import ordering

        p = policy(session, owner)
        current = dict(session.execute(select(Job.id, Job.snapshot["experience_scope"]).where(
            Job.owner == owner, Job.id.in_([item["source_job_id"] for item in strategies]))).all())
        for item in strategies:
            if (not ordering.enabled(settings()) or not p.enabled
                    or current.get(item["source_job_id"]) != ["record", ordering.ENGINE, p.revision]):
                item.update(compatible=False, unavailable_reason="changed_reading_policy")
    checks = [(item, row.website_id, row.manifest["peer_key"]) for item, row in zip(items, rows)
              if item["compatible"] and "recovery" in item]
    if checks:
        pairs = set(session.execute(_source(owner).where(
            AgentTask.model_calls == 3, MemoryEntry.usefulness >= 0,
            MemoryEntry.dedupe_key.in_([key for _, _, key in checks])
        ).with_only_columns(Job.website_id, MemoryEntry.dedupe_key)))
        for item, site, key in checks:
            if (site, key) not in pairs:
                item.update(compatible=False, unavailable_reason="missing_render_example")
    return items


def discover(session, owner, offset, limit, website_id=None):
    if not settings().memory_enabled or not settings().agent_memory_enabled or not policy(session, owner).enabled:
        return {"items": [], "total": 0}
    q = _eligible(session, owner)
    if website_id:
        q = q.where(SkillRevision.website_id == website_id)
    rows = session.scalars(q.order_by(SkillRevision.version.desc()).offset(offset).limit(limit)).all()
    return {"items": presented(session, owner, rows),
            "total": session.scalar(select(func.count()).select_from(q.subquery()))}


def review(session, owner, identifier, decision):
    _enabled(session, owner, lock=True)
    row = session.scalar(_eligible(session, owner).where(SkillRevision.id == identifier))
    if not row:
        raise HTTPException(404, "Eligible version not found")
    if row.revision != decision.revision or row.digest != decision.digest or row.state == "retired":
        raise HTTPException(409, "Skill state changed; refresh before reviewing")
    change_active = row.state == "active" or decision.action != "retire"
    if decision.action == "retire":
        row.state = "retired"
        session.add(MemoryTombstone(owner=owner, dedupe_key=retirement_key(row), memory_id=row.id))
    else:
        expected = "candidate" if decision.action == "approve" else "superseded"
        if row.state != expected or (expected == "superseded" and not row.reviewed_at):
            raise HTTPException(409, "Invalid approval or rollback target")
        if row.last_action == "adverse_replay":
            raise HTTPException(409, "A later comparison suspended this strategy")
        if not _compatible(row):
            raise ValueError("Skill version or evaluation changed")
        if "mapping" in row.manifest and not decision.acknowledge_mapping:
            raise HTTPException(409, "Read-only mapping requires explicit acknowledgement")
        if "lookup" in row.manifest and not decision.acknowledge_lookup:
            raise HTTPException(409, "Read-only field selection requires explicit acknowledgement")
        if "ordering" in row.manifest and not decision.acknowledge_ordering:
            raise HTTPException(409, "A change to reading order requires explicit acknowledgement")
        if "recovery" in row.manifest and not decision.acknowledge_recovery:
            raise HTTPException(409, "Passive render recovery requires explicit acknowledgement")
        _revalidate(session, row)
        active = session.scalar(select(SkillRevision).where(SkillRevision.owner == owner,
                                SkillRevision.skill_id == row.skill_id, SkillRevision.state == "active"))
        if active:
            if decision.action == "approve" and active.version > row.version:
                raise HTTPException(409, "A newer version is already active")
            active.state, active.last_action = "superseded", "superseded"
            session.flush()
        row.state = "active"
    if change_active:
        # Invalidate every stale promotion/rollback form for this stream even
        # when the selected version was not itself the old active version.
        session.execute(update(SkillRevision).where(
            SkillRevision.owner == owner, SkillRevision.skill_id == row.skill_id,
            SkillRevision.id != identifier, SkillRevision.state.in_(["candidate", "superseded"])
        ).values(revision=SkillRevision.revision + 1))
    row.last_action, row.reviewed_at = decision.action, time.time()
    row.revision += 1
    session.flush()
    return row

def retirement_key(row):
    return _hash([row.owner, "retired-skill", row.digest])


def quarantine_restored(session):
    """An old backup cannot prove that an approval is still current."""
    session.execute(update(SkillRevision).where(SkillRevision.state.in_(["active", "superseded"]))
                    .values(state="candidate", revision=SkillRevision.revision + 1,
                            last_action=case((SkillRevision.last_action == "adverse_replay", "adverse_replay"),
                                             else_="restore"), reviewed_at=None))
