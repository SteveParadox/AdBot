"""Require corroborating verified render transitions before proposing or using a skill."""
from dataclasses import asdict, dataclass, replace
import json
import math
import re
import time

from sqlalchemy import select

from ...agent.budgeting import adaptive_budget
from ...agent.claim_review import publishable
from ...agent.review_protocol import digest
from ...agent.routing import select_route
from ...db import AgentStep, AgentTask, Job, MemoryEntry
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
    display: recovery.Display
    peer_expiry: float | None = None
    peer_key: str = ""
    peer_trace: str = ""


def _settled(job, task, *, finalizing):
    budget = task.memory["adaptive_budget"]
    if not isinstance(budget, dict) or type(job.started_at) not in (int, float) or not math.isfinite(job.started_at):
        return False
    expected = adaptive_budget(task.objective, select_route(task.objective, task.options), task.options,
                               started_at=job.started_at, duration=job.snapshot["configuration"]["max_duration_seconds"],
                               previous=budget)
    # The fenced worker records the episode just before setting completed_at.
    # Every replay, including explicit proposals, requires the final timestamp.
    now = time.time()
    completed = job.completed_at
    if completed is None and finalizing and job.lease_token and job.lease_until > now:
        completed = now
    if (digest(expected) != digest(budget) or budget["tier"] != "simple" or budget["max_steps"] < 2
            or budget["max_model_calls"] < 3 or budget["max_tokens"] < task.prompt_tokens + task.completion_tokens
            or type(completed) not in (float, int) or not job.created_at <= job.started_at <= completed <= now
            or completed > budget["deadline"] or not math.isfinite(task.model_latency_ms) or task.model_latency_ms < 0):
        return False
    requests = task.memory.get("model_requests", [])
    usage = list(task.memory.get("model_usage", {}).values())
    if (not usage or len(usage) > 3 or type(task.model_calls) is not int or task.model_calls != 3
            or [r.get("purpose") for r in requests] != ["decide", "synthesize", "verify"]
            or not all(isinstance(r.get(k), str) and r[k].strip() for r in requests for k in ("provider", "model"))
            or not all(type(r.get(k)) is int and r[k] > 0 for r in requests for k in (
                "request_chars", "estimated_input_tokens"))):
        return False
    for direction, total in (("input", task.prompt_tokens), ("output", task.completion_tokens)):
        counters = [row[k + direction] for row in usage for k in ("reported_", "estimated_")]
        if (type(total) is not int or total <= 0 or not all(type(v) is int and v >= 0 for v in counters)
                or sum(counters) != total):
            return False
    return True


def _confirmed(session, job, task, episode):
    from ..memory.experience import describe

    p = episode.properties
    return (episode.usefulness >= 0 and p.get("worker_receipt") == "confirmed" and p.get("outcome") == "verified"
            and p.get("route") == "informational" and p.get("strategy") == "default" and p.get("model_calls") == "3"
            and p == describe(session, job, task, "verified", receipt=True))


def source(session, job, task, *, corroborate=True, required_peer=None, finalizing=False):
    """Use the worker's first action and its *post*-action evidence, never a model rationale."""
    if (job.status != "completed" or job.retry_count or job.execution_state.get("objective_outcome", {}).get(
            "outcome") != "verified_complete" or task.model_calls != 3
            or any(key in job.execution_state for key in ("lookup_proposed", "refresh_proposed", "refresh_dispatched"))
            or task.memory.get("render_probe") or not recovery.eligible(task.objective, task.options, task.memory)
            or not task.memory.get("review_stamp") or not publishable(task.result, task.memory, require_receipt=True)
            or not _settled(job, task, finalizing=finalizing)):
        raise ValueError("A worker-confirmed render transition is required")
    steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number).limit(3)).all()
    if [s.number for s in steps] != [1, 2] or any(
            s.status != "succeeded" or s.user_answer != "" or s.approved is not None for s in steps):
        raise ValueError("Expected exactly two autonomous steps")
    first, last = steps
    before, after = first.observation, last.observation
    result = first.outcome
    pattern = recovery.profile(task.objective, before)
    if (not pattern or not job.started_at <= first.created_at <= last.created_at <= (job.completed_at or time.time())
            or first.decision.get("decision") != "OBSERVE"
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
                    task.options, job.snapshot, task.objective, task.mode, first.id, last.id, before, result,
                    job.started_at, first.created_at, last.created_at, task.memory["adaptive_budget"],
                    task.memory["model_requests"], task.memory["model_usage"], task.model_latency_ms])
    subject = re.sub("[^a-z0-9]", "", before["title"].lower())
    material = Source(pattern, origin, trace, reading.reference, subject, recovery.display(before))
    return _bind_peer(session, job, material, required_peer) if corroborate else material


def recent(session, owner, website_id):
    """Only short retention metadata enters discovery. No task or page bodies."""
    from . import registry

    candidates = registry._source(owner).where(Job.website_id == website_id, AgentTask.model_calls == 3)
    compact = candidates.with_only_columns(Job.id, MemoryEntry.id, MemoryEntry.usefulness)
    return [(job_id, episode_id, score, digest([recovery.ENGINE, owner, website_id, episode_id]))
            for job_id, episode_id, score in session.execute(
                compact.order_by(Job.completed_at.desc(), Job.id, MemoryEntry.id).limit(PEER_LIMIT + 1))]


def peers(recent_rows, source_job_id):
    return [row for row in recent_rows if row[0] != source_job_id][:PEER_LIMIT]


def _bind_peer(session, job, material, required):
    """Pin the corroborating trace at proposal. Never substitute a different teacher."""
    from . import registry

    for peer_id, episode_id, score, key in peers(recent(session, job.owner, job.website_id), job.id):
        if score < 0 or required is not None and required != key:
            continue
        try:
            current = session.execute(registry._source(job.owner).where(
                Job.id == peer_id, Job.website_id == job.website_id, MemoryEntry.id == episode_id)).first()
            if not current:
                continue
            peer, task, episode = current
            if not _confirmed(session, peer, task, episode):
                continue
            registry._check_episode(session, peer, task, episode)
            other = source(session, peer, task, corroborate=False)
            if (other.origin == material.origin and other.pattern == material.pattern
                    and other.subject != material.subject and other.reference != material.reference):
                expiry = min(episode.expires_at, episode.valid_until or episode.expires_at)
                return replace(material, peer_expiry=expiry, peer_key=key, peer_trace=other.trace)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration):
            continue
    raise ValueError("A second current verified demonstration on a different subject is required")


def stream(site, origin, pattern):
    return digest([site, origin, recovery.CAPABILITY, asdict(pattern)])


def candidate(session, job, task, episode, material, version, *, existing):
    if not _confirmed(session, job, task, episode) or existing is not None and not compatible_manifest(existing):
        raise ValueError("A compatible verified source is required")
    peer_expiry = material.peer_expiry
    if peer_expiry is None:
        raise ValueError("Uncorroborated episode")
    manifest = {"fields": [], "engine": recovery.ENGINE, "permission": recovery.PERMISSION,
                "capability": recovery.CAPABILITY, "budget": recovery.BUDGET, "operations": [op.value for op in OPERATIONS],
                "episode": episode.id, "site": job.website_id, "source_digest": material.trace,
                "peer_key": material.peer_key, "peer_trace": material.peer_trace,
                "origin_digest": material.origin, "recovery": asdict(material.pattern)}
    key = stream(job.website_id, material.origin, material.pattern)
    plan = SkillCandidate(key, version, job.owner, json.dumps(manifest, sort_keys=True),
                          job.id, (material.reference,), OPERATIONS)
    panel_id = existing["validation"]["panel_id"] if existing is not None else None
    tests = validation.evaluate(plan.content_digest(), material.display, material.pattern, panel_id)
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
            and all(type(m.get(k)) is int for k in ("fixture_count", "failed_fixtures"))
            and all(isinstance(m.get(k), str) and re.fullmatch("[a-f0-9]{64}", m[k])
                    for k in ("peer_key", "peer_trace", "origin_digest", "source_digest"))
            and m["fixture_count"] == validation.SIZE and m["failed_fixtures"] == 0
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

