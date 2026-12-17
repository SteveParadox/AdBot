"""Memory management within native authenticated workspace APIs."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ...api_support import Limit, Offset, Owner
from ...config import settings
from ...db import MemoryEntry, MemoryVersion, Session, transaction
from . import service
from .schemas import Batch, BulkDelete, Candidate, Correction, Feedback, Retention, Search

router = APIRouter(prefix="/api/memory/v1", tags=["memory"])
Namespace = Annotated[str, Query(min_length=1, max_length=36)]


def invalid(function):
    try:
        return function()
    except ValueError:
        raise HTTPException(422, "Memory rejected: check content, provenance, scope or quota") from None
    except IntegrityError:
        raise HTTPException(409, "Memory changed; reload and retry") from None


@router.get("/memories")
def memories(owner: Owner, namespace: Namespace = "workspace", category: str | None = None,
             state: str | None = None, offset: Offset = 0, limit: Limit = 25):
    with Session() as session:
        scope = service.Scope(owner, namespace)
        service.guard(session, scope)
        where = service.visible(scope)
        if category:
            where &= MemoryEntry.category == category
        if state:
            where &= MemoryEntry.state == state
        query = select(MemoryEntry).where(where).order_by(MemoryEntry.created_at.desc(), MemoryEntry.id)
        count = session.scalar(select(func.count()).select_from(query.subquery()))
        return {"items": [service.public(r) for r in session.scalars(query.offset(offset).limit(limit))], "total": count}


@router.post("/memories", status_code=201)
def create(data: Candidate, owner: Owner):
    def write():
        with transaction() as session:
            row = service.ingest(session, owner, data)
            if row is None:
                raise HTTPException(409, "Memory disabled, below threshold or previously deleted")
            return service.public(row)
    return invalid(write)


@router.get("/memories/{identifier}")
def memory(identifier: str, owner: Owner, namespace: Namespace = "workspace"):
    with Session() as session:
        row = service.entry_for(session, service.Scope(owner, namespace), identifier)
        return {**service.public(row), "versions": [
            {"revision": v.revision, "recorded_at": v.recorded_at, "reason": v.reason, "snapshot": v.snapshot}
            for v in session.scalars(select(MemoryVersion).where(MemoryVersion.memory_id == identifier)
                                    .order_by(MemoryVersion.revision.desc()).limit(50))]}


@router.post("/search")
def search(data: Search, owner: Owner):
    def read():
        with transaction() as session:
            # Agent identities are internal. Management search never impersonates
            # a caller-supplied agent or shared task.
            return service.retrieve(session, service.Scope(owner, data.namespace), data)
    return invalid(read)


@router.patch("/memories/{identifier}")
def correct(identifier: str, data: Correction, owner: Owner, namespace: Namespace = "workspace"):
    def write():
        with transaction() as session:
            return service.public(service.correct(session, service.Scope(owner, namespace), identifier, data))
    return invalid(write)


@router.delete("/memories/{identifier}", status_code=204)
def remove(identifier: str, owner: Owner, namespace: Namespace = "workspace"):
    with transaction() as session:
        service.forget(session, service.Scope(owner, namespace), [identifier])


@router.post("/delete")
def bulk_remove(data: BulkDelete, owner: Owner, namespace: Namespace = "workspace"):
    with transaction() as session:
        return {"deleted": service.forget(session, service.Scope(owner, namespace), data.ids)}


@router.post("/consolidate")
def consolidate(owner: Owner, namespace: Namespace = "workspace"):
    return invalid(lambda: run_consolidation(owner, namespace))


def run_consolidation(owner, namespace):
    with transaction() as session:
        return {"status": "completed", **service.consolidate(session, service.Scope(owner, namespace))}


@router.get("/graph")
def graph(owner: Owner, entity: Annotated[str, Query(min_length=1, max_length=200)],
          namespace: Namespace = "workspace", at: float | None = None, known_at: float | None = None,
          depth: Annotated[int, Query(ge=1, le=4)] = 1):
    with Session() as session:
        return service.graph(session, service.Scope(owner, namespace), entity, at, depth, known_at)


@router.get("/conflicts")
def conflicts(owner: Owner, namespace: Namespace = "workspace", offset: Offset = 0, limit: Limit = 25):
    return memories(owner, namespace, state="disputed", offset=offset, limit=limit)


@router.get("/statistics")
def statistics(owner: Owner):
    with transaction() as session:
        rows = session.execute(select(MemoryEntry.state, func.count(), func.sum(MemoryEntry.size_bytes)).where(
            MemoryEntry.owner == owner).group_by(MemoryEntry.state)).all()
        return {"states": {state: count for state, count, _ in rows}, "records": sum(n for _, n, _ in rows),
                "content_bytes": service.storage_usage(session, owner), "max_records": settings().memory_max_records,
                "max_bytes": settings().memory_max_bytes, "operator_enabled": settings().memory_enabled,
                "vector_available": service.pgvector_available(session)}


@router.get("/retention")
def retention(owner: Owner):
    with transaction() as session:
        row = service.policy(session, owner)
        return {"revision": row.revision, "enabled": row.enabled, "retention_days": row.retention_days}


@router.put("/retention")
def configure(data: Retention, owner: Owner):
    with transaction() as session:
        row = service.policy(session, owner, lock=True)
        if row.revision != data.revision:
            raise HTTPException(409, "Memory settings changed; reload")
        row.enabled, row.retention_days = data.enabled, data.retention_days
        row.revision += 1
        import time
        row.updated_at = time.time()
        # Shortening retention applies to existing memories, not only new writes.
        from ...db import AgentMemory
        earliest = func.min if session.get_bind().dialect.name == "sqlite" else func.least
        for model in (MemoryEntry, AgentMemory):
            session.execute(update(model).where(model.owner == owner).values(
                expires_at=earliest(model.expires_at, model.created_at + data.retention_days * 86400)))
        return {"revision": row.revision, "enabled": row.enabled, "retention_days": row.retention_days}


@router.get("/export")
def export(owner: Owner, namespace: Namespace = "workspace", offset: Offset = 0, limit: Limit = 200):
    # Paginated JSON export, no embeddings, operational identifiers or executable CSV.
    return {"format": "adbot-memory-v1", **memories(owner, namespace, offset=offset, limit=limit)}


@router.delete("/workspace")
def forget_workspace(owner: Owner, limit: Limit = 200):
    """Disable ingestion first; remove one bounded batch across all scopes."""
    from ...db import AgentMemory
    with transaction() as session:
        p = service.policy(session, owner, lock=True)
        p.enabled = False
        p.revision += 1
        rows = session.scalars(select(MemoryEntry).where(MemoryEntry.owner == owner).order_by(MemoryEntry.id).limit(limit)).all()
        count = 0
        for row in rows:
            if session.get(MemoryEntry, row.id):
                count += service.forget(session, service.Scope(owner, row.namespace, row.task_id, row.agent_id), [row.id])
        from sqlalchemy import delete
        # Legacy rows cannot reappear when the unified feature is later disabled.
        old = session.scalars(select(AgentMemory.id).where(AgentMemory.owner == owner).limit(limit)).all()
        session.execute(delete(AgentMemory).where(AgentMemory.id.in_(old)))
        remaining = session.scalar(select(func.count()).select_from(MemoryEntry).where(MemoryEntry.owner == owner))
        remaining += session.scalar(select(func.count()).select_from(AgentMemory).where(AgentMemory.owner == owner))
        return {"deleted": count + len(old), "remaining": remaining, "ingestion_enabled": False}


@router.post("/ingest")
def ingest_batch(data: Batch, owner: Owner):
    def write():
        if len(data.items) > settings().memory_batch_size:
            raise HTTPException(422, "Memory batch limit exceeded")
        with transaction() as session:
            rows = [service.ingest(session, owner, candidate) for candidate in data.items]
            return {"items": [service.public(row) for row in rows if row is not None],
                    "skipped": sum(row is None for row in rows)}
    return invalid(write)


@router.put("/memories/{identifier}/feedback")
def rate_memory(identifier: str, data: Feedback, owner: Owner, namespace: Namespace = "workspace"):
    """One owner judgment per memory. Repeating the same rating adds no weight."""
    import time
    with transaction() as session:
        policy = service.policy(session, owner, lock=True)
        row = service.entry_for(session, service.Scope(owner, namespace), identifier)
        now = time.time()
        if (not settings().memory_enabled or not policy.enabled or row.revision != data.revision
                or row.state != "active" or row.expires_at <= now or row.valid_from > now
                or (row.valid_until is not None and row.valid_until <= now)):
            raise HTTPException(409, "Rating requires an active current memory revision")
        row.usefulness = 0 if data.helpful is None else (1 if data.helpful else -1)
        return {"id": row.id, "revision": row.revision, "usefulness": row.usefulness}


@router.get("/experience")
def experience(owner: Owner, namespace: Namespace):
    from .experience import summarize
    with transaction() as session:
        return summarize(session, service.Scope(owner, namespace))
