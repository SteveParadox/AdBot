"""Native task boundaries; no capture of browser state, credentials or raw histories."""
from sqlalchemy import select

from ...config import settings
from ...db import MemoryEntry, transaction
from .schemas import Candidate
from .service import Scope, best_effort, context, forget, ingest


def task_outcome(session, job, objective, result, conversation_id=None, *, require_corroboration=False):
    if not settings().memory_enabled:
        return
    namespace = job.website_id or "workspace"
    # An observation about a completed task is not a verified external fact.
    partial = result.get("quality") == "partial" or result.get("partial") or result.get("verification", {}).get("complete") is False
    label = "Partial result for task" if partial else "Completed authorized task"
    candidate = Candidate(category="episodic", kind="observation", namespace=namespace,
        source_job_id=job.id, conversation_id=conversation_id,
        content=f"{label}: {objective[:900]}", importance=.6,
        provenance=[{"type": "observation", "reference": f"task:{job.id}"}])
    ingest(session, job.owner, candidate, trusted=True)
    # Retain the episode and the user's partial result. A disputed fact
    # check cannot establish which of its conflicting findings to remember.
    if require_corroboration and any(c.get("kind") == "conflict" for c in result.get("claims", [])):
        return
    evidence = {e["id"]: e for e in result.get("evidence", []) if isinstance(e, dict) and e.get("id")}
    for claim in result.get("claims", [])[:settings().memory_batch_size]:
        ids = claim.get("evidence_ids", claim.get("evidence", []))
        # Inference, conflicts, recommendations and unbound model output are not facts.
        if claim.get("kind", "fact") != "fact" or not ids or not set(ids) <= evidence.keys():
            continue
        if require_corroboration and claim.get("independent_sources", 0) < 2:
            continue
        if claim.get("freshness") in {"stale", "mixed"} or any(
            evidence[i].get("offer_observation", {}).get("volatile_fields") for i in ids
        ):
            continue
        content = claim.get("text", "")
        if not 10 <= len(content) <= 4000:
            continue
        if claim.get("freshness") == "unknown":
            content = "Undated finding, recheck before use: " + content[:3950]
        refs = [{"type": "research", "reference": f"task:{job.id}", "evidence_ids": list(ids)}]
        item = Candidate(category="semantic", kind="research", namespace=namespace,
            source_job_id=job.id, conversation_id=conversation_id, content=content,
            confidence=.65, importance=.6, provenance=refs)
        # A single rejected source must not discard other useful, safe memories.
        best_effort(ingest, session, job.owner, item, trusted=True)


def task_context(owner, namespace, objective, task_id=None, budget=None):
    with transaction() as session:
        return best_effort(context, session, Scope(owner, namespace, task_id), objective, budget) or {"items": [], "tokens_upper_bound": 0}


def remove_sources(session, owner, *, jobs=None, conversation_id=None):
    """Remove derived data BEFORE existing parent-table CASCADEs run."""
    predicate = MemoryEntry.source_job_id.in_(jobs) if jobs is not None else MemoryEntry.conversation_id == conversation_id
    rows = list(session.scalars(select(MemoryEntry).where(MemoryEntry.owner == owner, predicate)))
    for row in rows:
        if session.get(MemoryEntry, row.id):
            forget(session, Scope(owner, row.namespace, row.task_id, row.agent_id), [row.id])


def migrate_legacy(session, owner, rows):
    """Explicit migration uses normal ingestion screening; never copies sessions."""
    from ...db import Job
    count = 0
    for old in rows[:settings().memory_batch_size]:
        job = session.get(Job, old.source_job_id) if old.source_job_id else None
        if job and job.owner == owner:
            task_outcome(session, job, old.objective, old.content)
            session.delete(old)
            count += 1
    return count


def filter_current(owner, items):
    import time
    if not items or not settings().memory_enabled:
        return []
    from .service import policy
    with transaction() as session:
        if not policy(session, owner).enabled:
            return []
        current = {r.id: r for r in session.scalars(select(MemoryEntry).where(MemoryEntry.owner == owner,
            MemoryEntry.id.in_([item["id"] for item in items]), MemoryEntry.expires_at > time.time(),
            MemoryEntry.state == "active"))}
        return [item for item in items if item["id"] in current and current[item["id"]].revision == item["revision"]]
