"""Require corroborating verified render transitions before proposing or using a skill."""
from dataclasses import asdict, dataclass, replace
import json
import re
import time

from sqlalchemy import select

from ...agent.claim_review import publishable
from ...agent.review_protocol import digest
from ...db import AgentStep, AgentTask, Job
from . import field_registry, recovery, recovery_validation as validation
from .contracts import SkillCandidate, SkillOperation, SkillValidation, eligible_for_review


OPERATIONS = (SkillOperation.PROPOSE_RENDER_REFRESH,)
PEER_LIMIT = 8


@dataclass(frozen=True, slots=True)
class Source:
    pattern: recovery.Pattern
    origin: str
    trace: str
    reference: str
    subject: str
    marker: str
    peer_expiry: float | None = None


def source(session, job, task, *, corroborate=True):
    """Use the worker's first action and its *post*-action evidence, never a model rationale."""
    if (job.status != "completed" or job.retry_count or job.execution_state.get("objective_outcome", {}).get(
            "outcome") != "verified_complete" or task.model_calls != 3
            or any(key in job.execution_state for key in ("lookup_proposed", "refresh_proposed", "refresh_dispatched"))
            or task.memory.get("render_probe") or not recovery.eligible(task.objective, task.options, task.memory)
            or not task.memory.get("review_stamp") or not publishable(task.result, task.memory, require_receipt=True)
            or [r.get("purpose") for r in task.memory.get("model_requests", [])] != ["decide", "synthesize", "verify"]):
        raise ValueError("A worker-confirmed render transition is required")
    steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number).limit(3)).all()
    if [s.number for s in steps] != [1, 2] or any(s.status != "succeeded" or s.user_answer for s in steps):
        raise ValueError("Expected exactly two autonomous steps")
    first, last = steps
    before, after = first.observation, last.observation
    result = first.outcome
    pattern = recovery.profile(task.objective, before)
    if (not pattern or first.decision.get("decision") != "OBSERVE"
            or any(first.decision.get(k) is not None for k in ("control_query", "target", "url", "text", "tab_id"))
            or result.get("decision_origin") != "model" or result.get("url_changed") is not False
            or not all(result.get(k) is True for k in (
                "page_changed", "content_changed", "information_progress", "same_document"))
            or not result["after_url"] == before["url"] == after["url"] or before["tabs"] != after["tabs"]
            or before["tab_id"] != after["tab_id"] or result.get("refresh_version") is not None
            or result["evidence_observation"] != {k: after[k] for k in (
                "url", "title", "http_status", "research_chunks", "relevance")}
            or last.decision.get("decision") != "COMPLETE"
            or last.outcome.get("decision_origin") != "evidence_acquisition"):
        raise ValueError("The observed transition is incomplete")
    origin = field_registry.scope(session, job, task, before["url"], observations=2)
    reading = field_registry.verified_reading(task, last, first.id)
    trace = digest([reading.fingerprint, task.memory["completion_digest"], job.execution_state["objective_outcome"],
                    task.options, job.snapshot, task.objective, task.mode, first.id, last.id, before, result])
    subject = re.sub("[^a-z0-9]", "", before["title"].lower())
    material = Source(pattern, origin, trace, reading.reference, subject, before["feedback"][0]["text"])
    return replace(material, peer_expiry=_peer_expiry(session, job, material)) if corroborate else material


def _peer_expiry(session, job, material):
    """A live prerequisite. Retain no copies or identifiers of other episodes.

    Removing, expiring or downvoting the last corroborating episode disables
    the recipe. A new verified example can satisfy this prerequisite again.
    """
    from . import registry

    recent = registry._source(job.owner).where(Job.id != job.id, Job.website_id == job.website_id,
                                               AgentTask.model_calls == 3).order_by(Job.completed_at.desc(), Job.id)
    for peer, task, episode in session.execute(recent.limit(PEER_LIMIT)):
        try:
            if (episode.properties.get("worker_receipt") != "confirmed"
                    or episode.properties.get("outcome") != "verified"):
                continue
            registry._check_episode(session, peer, task, episode)
            other = source(session, peer, task, corroborate=False)
            if (other.origin == material.origin and other.pattern == material.pattern
                    and other.subject != material.subject and other.reference != material.reference):
                return min(episode.expires_at, episode.valid_until or episode.expires_at)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration):
            continue
    raise ValueError("A second current verified demonstration on a different subject is required")


def stream(site, origin, pattern):
    return digest([site, origin, recovery.CAPABILITY, asdict(pattern)])


def candidate(session, job, episode, material, version, *, existing):
    if (episode.properties.get("worker_receipt") != "confirmed" or episode.properties.get("outcome") != "verified"
            or existing is not None and not compatible_manifest(existing)):
        raise ValueError("A compatible verified source is required")
    peer_expiry = material.peer_expiry
    if peer_expiry is None:
        raise ValueError("Uncorroborated episode")
    manifest = {"fields": [], "engine": recovery.ENGINE, "permission": recovery.PERMISSION,
                "capability": recovery.CAPABILITY, "budget": recovery.BUDGET, "operations": [op.value for op in OPERATIONS],
                "episode": episode.id, "site": job.website_id, "source_digest": material.trace,
                "origin_digest": material.origin, "recovery": asdict(material.pattern)}
    key = stream(job.website_id, material.origin, material.pattern)
    plan = SkillCandidate(key, version, job.owner, json.dumps(manifest, sort_keys=True),
                          job.id, (material.reference,), OPERATIONS)
    panel_id = existing["validation"]["panel_id"] if existing is not None else None
    tests = validation.evaluate(plan.content_digest(), material.marker, material.pattern, panel_id)
    manifest["validation"] = tests
    result = replace(plan, objective=json.dumps(manifest, sort_keys=True))
    record = SkillValidation(key, version, tests["challenges"], tests["challenges"] - tests["passed"],
                             True, job.owner, result.content_digest())
    now = time.time()
    if (not eligible_for_review(result, record) or not episode.valid_from <= now < min(episode.expires_at, peer_expiry)
            or episode.valid_until is not None and now >= episode.valid_until):
        raise ValueError("Recovery validation failed or a demonstration expired")
    return result, {**manifest, "fixture_count": record.fixture_count, "failed_fixtures": record.failed_fixtures,
                    "evidence_ids": [material.reference]}


def compatible_manifest(m):
    return (m.get("engine") == recovery.ENGINE and m.get("capability") == recovery.CAPABILITY
            and m.get("operations") == [op.value for op in OPERATIONS] and m.get("permission") == recovery.PERMISSION
            and m.get("budget") == recovery.BUDGET and validation.compatible(m.get("validation"))
            and m.get("fixture_count") == validation.SIZE and m.get("failed_fixtures") == 0
            and m.get("fields") == [] and "mapping" not in m and "lookup" not in m)


def compatible(row):
    m = row.manifest
    if not compatible_manifest(m):
        return False
    try:
        pattern = recovery.Pattern(**m["recovery"])
        bound = {k: v for k, v in m.items() if k not in {"evidence_ids", "fixture_count", "failed_fixtures"}}
        plan = SkillCandidate(row.skill_id, row.version, row.owner, json.dumps(bound, sort_keys=True),
                              row.source_job_id, tuple(m["evidence_ids"]), OPERATIONS)
        return (plan.content_digest() == row.digest and row.website_id == m["site"] and row.episode_id == m["episode"]
                and row.skill_id == stream(row.website_id, m["origin_digest"], pattern))
    except (KeyError, ValueError, TypeError):
        return False

