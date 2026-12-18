"""Native task boundaries; no capture of browser state, credentials or raw histories."""
import time

from sqlalchemy import select

from ...config import settings
from ...db import AgentTask, MemoryEntry, transaction
from .attribution import UNDATED, attribute, observed_fields
from .schemas import Candidate, NativeEpisode
from .service import Scope, best_effort, context, forget, ingest


def terminal_receipt_allows_learning(session, job, task):
    """Older captures have no worker outcome. Rebuild any modern receipt."""
    from ...agent.effects import check_receipts, uncertain
    from ...agent.outcomes import receipt_for
    state = getattr(job, "execution_state", {})
    if not isinstance(state, dict) or uncertain(state):
        return False
    if "objective_outcome" not in state:
        # Neither half of a modern terminal receipt may be discarded to
        # reinterpret the remaining task as pre-verification history.
        return not state.get("effect_ledger") and not (task and "completion_digest" in (task.memory or {}))
    receipt = state["objective_outcome"]
    if not task or task.job_id != job.id or not isinstance(receipt, dict) or receipt.get("outcome") != "verified_complete":
        return False
    # The worker independently checks publishability. This cross-check covers
    # the separate count, units, missing evidence and durable effect receipts.
    try:
        if not check_receipts(session, job, task):
            return False
        expected = receipt_for(task, job, task.result, publishable=True)
    except (KeyError, AttributeError, TypeError, ValueError, IndexError):
        return False
    return all(key in receipt and type(receipt[key]) is type(value) and receipt[key] == value
               for key, value in expected.items())


def task_outcome(session, job, objective, result, conversation_id=None, *, require_corroboration=False, legacy_expiry=None):
    if not settings().memory_enabled or job.status != "completed" or job.cancel_requested:
        return
    namespace = job.website_id or "workspace"
    # An observation about a completed task is not a verified external fact.
    partial = result.get("quality") == "partial" or result.get("partial") or result.get("verification", {}).get("complete") is False
    task = session.get(AgentTask, job.id) if job.job_type == "agent" else None
    state = getattr(job, "execution_state", None)
    modern = isinstance(state, dict) and "objective_outcome" in state
    if job.job_type == "agent" and (not settings().agent_memory_enabled or (
            not task and (modern or not terminal_receipt_allows_learning(session, job, task)))):
        return
    properties = {}
    if task:
        from .experience import describe
        if task.options.get("memory_enabled") is not True:
            return
        verification = result.get("verification", {})
        partial = (partial or not terminal_receipt_allows_learning(session, job, task)
                   or (modern and (objective != task.objective or result != task.result))
                   or verification.get("complete") is not True or verification.get("historical_unverified")
                   or any(check.get("met") is not True for check in verification.get("checks", [])))
        # Never replay an invalid modern receipt as a legacy success.
        receipt = False
        if modern or "completion_digest" in (task.memory or {}):
            from ...agent.claim_review import publishable
            receipt = publishable(result, task.memory, require_receipt=True)
            partial = partial or not receipt
        properties = describe(session, job, task, "partial" if partial else "verified", receipt=receipt)
    if legacy_expiry is not None and partial:
        return
    label = "Partial result for task" if partial else "Completed authorized task"
    candidate = NativeEpisode(namespace=namespace,
        source_job_id=job.id, conversation_id=conversation_id, properties=properties,
        content=f"{label}: {objective[:900]}", importance=.6,
        provenance=[{"type": "observation", "reference": f"task:{job.id}"}])
    episode = ingest(session, job.owner, candidate, trusted=True, expiry_limit=legacy_expiry)
    if job.job_type == "agent" and not episode:
        return
    # Migrating historical rows must never trigger new task output or proposals.
    if task and not partial and legacy_expiry is None and result.get("structured_records"):
        from ..skills.registry import on_verified_capture
        best_effort(on_verified_capture, session, job, task, episode)
    elif (task and not partial and legacy_expiry is None and properties.get("route") == "informational"
          and properties.get("worker_receipt") == "confirmed" and len(result.get("claims", [])) == 1):
        from ..skills.registry import on_verified_lookup
        best_effort(on_verified_lookup, session, job, task, episode)
    if job.job_type == "agent" and partial:
        return
    # Retain the episode and the user's partial result. A disputed fact
    # check cannot establish which of its conflicting findings to remember.
    if require_corroboration and (result.get("evidence_graph", {}).get("conflicts")
                                  or any(c.get("kind") == "conflict" for c in result.get("claims", []))):
        return
    evidence = {e["id"]: e for e in result.get("evidence", []) if isinstance(e, dict) and e.get("id")}
    if len(evidence) != len(result.get("evidence", [])):
        return  # Ambiguous or missing identifiers cannot support a durable fact.
    observed = (observed_fields(session, job.id, evidence)
                if modern and properties.get("worker_receipt") == "confirmed" else set())
    verification = result.get("verification") or {}
    supported = {key for check in verification.get("checks", []) if check.get("met") is True
                 for key in check.get("evidence_ids", [])}
    checked = {check.get("criterion"): set(check.get("evidence_ids", []))
               for check in verification.get("checks", []) if check.get("met") is True}
    for number, claim in enumerate(result.get("claims", [])[:settings().memory_batch_size], 1):
        ids = claim.get("evidence_ids", claim.get("evidence", []))
        # Inference, conflicts, recommendations and unbound model output are not facts.
        if claim.get("kind", "fact") != "fact" or not ids or not set(ids) <= evidence.keys():
            continue
        if job.job_type == "agent" and verification and (not set(ids) <= supported or any(
                evidence[i].get("verification_status") != "verified" for i in ids)):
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
        if task:
            # A goal-level verdict with another valid citation does not verify
            # this particular claim. Require exact text or a claim-specific check.
            exact = all(" ".join(evidence[i].get("quote", "").split()) == " ".join(content.split()) for i in ids)
            if not exact and checked.get(f"Claim {number}: {content}") != set(ids):
                continue
        binding = attribute(content, [evidence[i] for i in ids], objective, observed)
        if binding is None:
            continue
        if claim.get("freshness") == "unknown":
            content = UNDATED + content[:3950]
        refs = [{"type": "research", "reference": f"task:{job.id}", "evidence_ids": list(ids)}]
        item = Candidate(category="semantic", kind="research", namespace=namespace,
            source_job_id=job.id, conversation_id=conversation_id, content=content,
            confidence=.65, importance=.6, provenance=refs, **binding)
        # A single rejected source must not discard other useful, safe memories.
        best_effort(ingest, session, job.owner, item, trusted=True, expiry_limit=legacy_expiry)
    return episode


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
    from ...db import AgentMemory, Job
    from .service import policy

    if not settings().memory_enabled or not settings().agent_memory_enabled or not policy(session, owner, lock=True).enabled:
        return 0
    count = 0
    for identifier in dict.fromkeys(row.id for row in rows[:settings().memory_batch_size]):
        source = session.execute(select(AgentMemory, Job, AgentTask)
            .join(Job, Job.id == AgentMemory.source_job_id).join(AgentTask, AgentTask.job_id == Job.id)
            .where(AgentMemory.id == identifier, AgentMemory.owner == owner, AgentMemory.expires_at > time.time(),
                   Job.owner == owner, Job.job_type == "agent", Job.website_id == AgentMemory.website_id)
            .execution_options(populate_existing=True)).first()
        if not source:
            continue
        old, job, task = source
        if old.objective != task.objective or old.content != task.result:
            continue
        episode = task_outcome(session, job, task.objective, task.result, legacy_expiry=old.expires_at)
        if episode and episode.state == "active" and episode.expires_at > time.time():
            session.delete(old)
            count += 1
    return count


def filter_current(owner, items):
    if (not isinstance(items, list) or not items or not settings().memory_enabled
            or not settings().memory_context_tokens or len(items) > 16):
        return []
    if any(not isinstance(item, dict) or not isinstance(item.get("id"), str)
           or type(item.get("revision")) is not int for item in items):
        return []
    from .service import policy, public, uncontested
    from .relevance import pack
    with transaction() as session:
        if not policy(session, owner).enabled:
            return []
        now = time.time()
        current = {r.id: r for r in session.scalars(select(MemoryEntry).where(
            MemoryEntry.owner == owner, MemoryEntry.namespace == "workspace", MemoryEntry.access == "workspace",
            MemoryEntry.id.in_([item["id"] for item in items]), MemoryEntry.expires_at > now,
            MemoryEntry.valid_from <= now, (MemoryEntry.valid_until.is_(None) | (MemoryEntry.valid_until > now)),
            MemoryEntry.state == "active"))}
        # Research hints are workspace-only; rebuild from the current row, never
        # forward a mutable checkpoint payload simply because its ID survived.
        eligible = {row.id: row for item in items
                    if (row := current.get(item["id"])) and row.revision == item["revision"]}
        return pack((public(row) for row in uncontested(session, eligible.values(), now)),
                    settings().memory_context_tokens)
