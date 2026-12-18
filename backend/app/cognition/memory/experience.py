"""Bounded operator-visible experience summaries. No automatic policy tuning."""
from collections import defaultdict
import time

from sqlalchemy import func, select

from ...config import settings
from ...db import AgentStep, Job, MemoryEntry
from ..skills.contracts import lookup_dispatch_stamp
from .schemas import NativeEpisode, episode_bound
from .service import guard, ingest, policy, visible

ROUTES = {"configured_extraction", "workflow", "informational", "comparison", "research", "general",
          "enumeration", "structured_discovery", "directory_collection", "navigation", "form", "download"}
FAILURES = {"uncertain_submission", "model_call_budget", "navigation", "policy_restriction",
            "model_token_budget", "model_context_limit", "provider_throttling", "provider_error",
            "classification", "export", "extraction", "timeout", "browser", "configuration", "verification"}


def _actions(session, job):
    """Only fixed worker labels and counts cross into reusable experience."""
    rows = session.execute(select(
        AgentStep.status, AgentStep.decision["decision"].as_string(),
        AgentStep.outcome["decision_origin"].as_string(), AgentStep.outcome["mapping_version"].as_string(),
        AgentStep.outcome["lookup_version"].as_string(), AgentStep.outcome["refresh_version"].as_string(), AgentStep.id,
    ).where(AgentStep.job_id == job.id).order_by(AgentStep.number).limit(settings().agent_max_steps)).all()
    strategy, version = "default", ""
    proposal = job.execution_state.get("lookup_proposed")
    refresh = job.execution_state.get("refresh_proposed")
    for status, action, origin, number, lookup, recovered, step_id in rows:
        if action == "OBSERVE" and (stamp := lookup_dispatch_stamp(job, step_id, refresh)):
            attempted = (status in {"failed", "interrupted"} or status == "succeeded" and origin == "reviewed_render_skill"
                         and str(refresh["version"]) == str(recovered))
            if attempted and job.execution_state.get("refresh_dispatched") == stamp:
                strategy, version = "reviewed_render_skill", str(refresh["version"])
                break
        if action == "COMPLETE" and (stamp := lookup_dispatch_stamp(job, step_id, proposal)):
            attempted = (status == "failed" or status == "succeeded" and origin == "reviewed_field_skill"
                         and str(proposal["version"]) == str(lookup))
            if attempted and job.execution_state.get("lookup_dispatched") == stamp:
                strategy, version = "reviewed_field_skill", str(proposal["version"])
                break
        if status != "succeeded" or action != "CAPTURE_RECORDS":
            continue
        if (origin == "reviewed_table_skill" and job.execution_state.get("mapping_proposed") is True
                and str(number).isascii() and str(number).isdigit() and 0 < len(str(number)) <= 18):
            strategy, version = "reviewed_table_skill", str(number)
            break
        if origin == "model":
            strategy = "model_mapping"
        elif strategy == "default":
            strategy = "deterministic_capture"
    return {"strategy": strategy, "mapping_version": version if strategy == "reviewed_table_skill" else "",
            **({"lookup_version": version} if strategy == "reviewed_field_skill" else {}),
            **({"refresh_version": version} if strategy == "reviewed_render_skill" else {}),
            "successful_steps": str(sum(row.status == "succeeded" for row in rows)),
            "failed_steps": str(sum(row.status == "failed" for row in rows)),
            "verification_failures": str(sum(status == "failed" and action == "COMPLETE"
                                              for status, action, *_ in rows))}


def describe(session, job, task, outcome, *, receipt=False):
    memory = task.memory or {}
    planning = memory.get("planning") or {}
    route = planning.get("route") or (memory.get("execution_route") or {}).get("name")
    tier = (memory.get("adaptive_budget") or {}).get("tier")
    failure = (job.execution_state.get("failure") or {}).get("category") if outcome == "failed" else None
    if outcome == "failed" and memory.get("verification_feedback") and failure == "execution":
        failure = "verification"
    requests = memory.get("model_requests") or []
    provider = requests[-1].get("provider") if requests else None
    # Only bounded classifications and counts. No errors, prompts, URLs,
    # cookies, raw responses, model reasoning, or page-controlled labels.
    return {
        **_actions(session, job),
        "worker_receipt": "confirmed" if receipt and outcome == "verified" else "unconfirmed",
        "outcome": outcome,
        "route": route if route in ROUTES else "other",
        "tier": tier if tier in {"configured", "simple", "moderate", "complex"} else "unknown",
        "failure": (failure if failure in FAILURES else "execution") if outcome == "failed" else "",
        "pages": str(job.pages_visited),
        "retries": str(job.retry_count),
        "replans": str(len(planning.get("replans") or [])),
        "model_calls": str(task.model_calls),
        "tokens": str(task.prompt_tokens + task.completion_tokens),
        "input_tokens": str(task.prompt_tokens),
        "output_tokens": str(task.completion_tokens),
        "model_ms": str(round(task.model_latency_ms)),
        "provider": provider if provider in {"local", "groq", "nvidia", "openrouter", "google"} else "other",
        "provider_failures": str(len(memory.get("provider_failures") or [])),
    }


def record_failed(session, job, task):
    if (not settings().memory_enabled or not settings().agent_memory_enabled or task.options.get("memory_enabled") is not True
            or job.status != "failed" or job.cancel_requested or task.job_id != job.id):
        return
    props = describe(session, job, task, "failed")
    # The original objective is needed for relevance, and passes the same
    # screening and erasure path as the existing successful episode.
    candidate = NativeEpisode(namespace=job.website_id,
        source_job_id=job.id, importance=.4, properties=props,
        content=f"Failed {props['route']} task ({props['failure']}): {task.objective[:900]}",
        provenance=[{"type": "observation", "reference": f"task:{job.id}"}])
    ingest(session, job.owner, candidate, trusted=True)


def _cohorts(observations):
    """Descriptive retained history, never an automatic promotion verdict."""
    groups = defaultdict(list)
    for obs in observations:
        version = obs.get("lookup_version") or obs.get("refresh_version") or obs.get("mapping_version", "")
        groups[obs.get("strategy", "legacy"), version].append(obs)
    results = []
    for (strategy, version), items in sorted(groups.items()):
        adverse = sum(obs["outcome"] == "failed" or obs["feedback"] < 0 for obs in items)
        results.append({
            "strategy": strategy, "version": int(version) if version else None, "tasks": len(items),
            "worker_verified": sum(obs.get("worker_receipt") == "confirmed" for obs in items),
            "failed": sum(obs["outcome"] == "failed" for obs in items),
            "partial": sum(obs["outcome"] == "partial" for obs in items),
            "helpful": sum(obs["feedback"] > 0 for obs in items),
            "unhelpful": sum(obs["feedback"] < 0 for obs in items),
            "review_recommended": strategy in {
                "reviewed_table_skill", "reviewed_field_skill", "reviewed_render_skill"} and adverse >= 2,
            **{key: sum(int(obs.get(key, 0)) for obs in items) for key in (
                "input_tokens", "output_tokens", "model_calls", "model_ms", "successful_steps",
                "failed_steps", "verification_failures")},
        })
    return results


def _valid(properties):
    """Restrict even restored summaries to the worker's fixed vocabulary."""
    numbers = ("model_calls", "tokens", "model_ms", "retries", "provider_failures", "replans")
    optional = ("input_tokens", "output_tokens", "successful_steps", "failed_steps", "verification_failures")
    version = properties.get("lookup_version") or properties.get("refresh_version") or properties.get("mapping_version", "")
    strategy = properties.get("strategy", "legacy")
    receipt = properties.get("worker_receipt", "unconfirmed")
    return (
        properties.get("outcome") in {"verified", "failed", "partial"}
        and receipt in {"confirmed", "unconfirmed"}
        and (receipt != "confirmed" or properties["outcome"] == "verified")
        and properties.get("route") in ROUTES | {"other"}
        and properties.get("tier") in {"configured", "simple", "moderate", "complex", "unknown"}
        and properties.get("failure") in FAILURES | {"", "execution"}
        and (properties["outcome"] == "failed") == bool(properties["failure"])
        and strategy in {"default", "reviewed_table_skill", "reviewed_field_skill", "reviewed_render_skill",
                         "deterministic_capture", "model_mapping", "legacy"}
        and (strategy == "reviewed_table_skill") == bool(properties.get("mapping_version"))
        and (strategy == "reviewed_field_skill") == bool(properties.get("lookup_version"))
        and (strategy == "reviewed_render_skill") == bool(properties.get("refresh_version"))
        and (not version or version.isascii() and version.isdigit() and len(version) <= 18 and int(version) > 0)
        and all(k in properties for k in numbers)
        and all((value := properties.get(k, "0")).isascii() and value.isdigit() and len(value) <= 18
                for k in numbers + optional)
        and (not {"input_tokens", "output_tokens"}.intersection(properties)
             or {"input_tokens", "output_tokens"}.issubset(properties)
             and int(properties["tokens"]) == int(properties["input_tokens"]) + int(properties["output_tokens"]))
        and int(properties.get("verification_failures", 0)) <= int(properties.get("failed_steps", 0))
    )


def summarize(session, scope):
    guard(session, scope)
    if not settings().memory_enabled or not settings().agent_memory_enabled or not policy(session, scope.owner).enabled:
        return {"sample": 0, "groups": []}
    now = time.time()
    # Retries can leave several retained episodes with cumulative counters.
    # Select one terminal observation per task before applying the sample cap.
    order = (MemoryEntry.created_at.desc(), MemoryEntry.id)
    latest = select(MemoryEntry.id, func.row_number().over(
        partition_by=MemoryEntry.source_job_id, order_by=order).label("position")).where(
        visible(scope), MemoryEntry.state == "active", MemoryEntry.category == "episodic",
        MemoryEntry.kind == "observation", MemoryEntry.source_job_id.is_not(None),
        MemoryEntry.expires_at > now, MemoryEntry.valid_from <= now,
        MemoryEntry.valid_until.is_(None) | (MemoryEntry.valid_until > now)
    ).subquery()
    query = select(MemoryEntry.properties, MemoryEntry.usefulness, MemoryEntry.provenance,
                   MemoryEntry.source_job_id).join(latest, latest.c.id == MemoryEntry.id).join(
        Job, Job.id == MemoryEntry.source_job_id).where(
        latest.c.position == 1, Job.owner == scope.owner, Job.website_id == scope.namespace,
        Job.job_type == "agent").order_by(*order).limit(settings().memory_candidates)
    buckets = defaultdict(list)
    for properties, feedback, provenance, job_id in session.execute(query):
        if (episode_bound(provenance, job_id) and isinstance(properties, dict)
                and all(isinstance(v, str) for v in properties.values())
                and _valid(properties)):
            buckets[properties["route"], properties["tier"]].append({**properties, "feedback": feedback})
    groups = []
    for (route, tier), observations in sorted(buckets.items()):
        failures = defaultdict(int)
        for obs in observations:
            if obs["failure"]:
                failures[obs["failure"]] += 1
        suggestions = []
        for failure, count in sorted(failures.items()):
            if count < 2:
                continue
            strategy = {
                "verification": "Evaluate earlier evidence collection before completion",
                "uncertain_submission": "Review external outcomes manually before any retry",
                "policy_restriction": "Review authorized source selection before planning",
                "model_token_budget": "Evaluate smaller context packs with the same verification checks",
                "model_context_limit": "Evaluate schema-compatible models with larger context",
                "extraction": "Compare capture mappings against labeled fields",
            }.get(failure, "Reproduce this failure on a representative fixture before changing strategy")
            suggestions.append({"failure": failure, "count": count, "proposal": strategy, "status": "unreviewed"})
        groups.append({"route": route, "tier": tier, "tasks": len(observations),
                       "worker_verified": sum(obs.get("worker_receipt") == "confirmed" for obs in observations),
                       "strategies": _cohorts(observations),
                       "verified": sum(obs["outcome"] == "verified" for obs in observations),
                       "partial": sum(obs["outcome"] == "partial" for obs in observations),
                       "after_replan": sum(obs["outcome"] == "verified" and int(obs["replans"]) > 0 for obs in observations),
                       "failures": dict(failures), "suggestions": suggestions,
                       **{key: sum(int(obs[key]) for obs in observations)
                          for key in ("model_calls", "tokens", "model_ms", "retries", "provider_failures")}})
    return {"sample": sum(group["tasks"] for group in groups), "groups": groups}
