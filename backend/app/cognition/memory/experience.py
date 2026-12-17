"""Bounded operator-visible experience summaries. No automatic policy tuning."""
from collections import defaultdict
import time

from sqlalchemy import select

from ...config import settings
from ...db import MemoryEntry
from .schemas import Candidate
from .service import guard, ingest, policy, visible

ROUTES = {"configured_extraction", "workflow", "informational", "comparison", "research", "general",
          "enumeration", "structured_discovery", "directory_collection", "navigation", "form", "download"}
FAILURES = {"uncertain_submission", "model_call_budget", "navigation", "policy_restriction",
            "model_token_budget", "model_context_limit", "provider_throttling", "provider_error",
            "classification", "export", "extraction", "timeout", "browser", "configuration", "verification"}


def describe(job, task, outcome):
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
        "outcome": outcome,
        "route": route if route in ROUTES else "other",
        "tier": tier if tier in {"configured", "simple", "moderate", "complex"} else "unknown",
        "failure": (failure if failure in FAILURES else "execution") if outcome == "failed" else "",
        "pages": str(job.pages_visited),
        "retries": str(job.retry_count),
        "replans": str(len(planning.get("replans") or [])),
        "model_calls": str(task.model_calls),
        "tokens": str(task.prompt_tokens + task.completion_tokens),
        "model_ms": str(round(task.model_latency_ms)),
        "provider": provider if provider in {"local", "groq", "nvidia", "openrouter", "google"} else "other",
        "provider_failures": str(len(memory.get("provider_failures") or [])),
    }


def record_failed(session, job, task):
    if (not settings().memory_enabled or not settings().agent_memory_enabled or not task.options.get("memory_enabled")
            or job.status != "failed" or job.cancel_requested or task.job_id != job.id):
        return
    props = describe(job, task, "failed")
    # The original objective is needed for relevance, and passes the same
    # screening and erasure path as the existing successful episode.
    candidate = Candidate(category="episodic", kind="observation", namespace=job.website_id,
        source_job_id=job.id, importance=.4, properties=props,
        content=f"Failed {props['route']} task ({props['failure']}): {task.objective[:900]}",
        provenance=[{"type": "observation", "reference": f"task:{job.id}"}])
    ingest(session, job.owner, candidate, trusted=True)


def summarize(session, scope):
    guard(session, scope)
    if not settings().memory_enabled or not policy(session, scope.owner).enabled:
        return {"sample": 0, "groups": []}
    now = time.time()
    query = select(MemoryEntry.properties).where(
        visible(scope), MemoryEntry.state == "active", MemoryEntry.category == "episodic",
        MemoryEntry.kind == "observation", MemoryEntry.source_job_id.is_not(None),
        MemoryEntry.expires_at > now, MemoryEntry.valid_from <= now,
        MemoryEntry.valid_until.is_(None) | (MemoryEntry.valid_until > now)
    ).order_by(MemoryEntry.created_at.desc(), MemoryEntry.id).limit(settings().memory_candidates)
    buckets = defaultdict(list)
    for properties in session.scalars(query):
        if properties.get("outcome") in {"verified", "failed", "partial"} and "route" in properties:
            buckets[properties["route"], properties["tier"]].append(properties)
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
                       "verified": sum(obs["outcome"] == "verified" for obs in observations),
                       "partial": sum(obs["outcome"] == "partial" for obs in observations),
                       "after_replan": sum(obs["outcome"] == "verified" and int(obs["replans"]) > 0 for obs in observations),
                       "failures": dict(failures), "suggestions": suggestions,
                       **{key: sum(int(obs[key]) for obs in observations)
                          for key in ("model_calls", "tokens", "model_ms", "retries", "provider_failures")}})
    return {"sample": sum(group["tasks"] for group in groups), "groups": groups}
