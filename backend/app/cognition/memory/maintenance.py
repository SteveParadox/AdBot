"""Bounded native scheduler operation; lease prevents concurrent maintenance."""
from sqlalchemy import select

from ...db import Job, MemoryEntry, transaction
from .service import Scope, consolidate, maintenance


def run_maintenance():
    import time
    from ...config import settings
    from ...db import Lease, uid
    now = time.time()
    with transaction() as session:
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
        stmt = insert(Lease).values(name="memory-maintenance", token=uid(), expires_at=now + 60)
        claim = stmt.on_conflict_do_update(index_elements=[Lease.name], set_={"token": stmt.excluded.token,
            "expires_at": stmt.excluded.expires_at}, where=Lease.expires_at < now).returning(Lease.name)
        if session.scalar(claim) is None:
            return {"skipped": "leased"}
        if session.scalar(select(Job.id).where(Job.status == "running").limit(1)):
            return {"skipped": "active workload"}
        result = maintenance(session)
        deadline = time.monotonic() + settings().memory_maintenance_timeout
        scopes = session.execute(select(MemoryEntry.owner, MemoryEntry.namespace).where(MemoryEntry.state == "active")
            .distinct().order_by(MemoryEntry.owner, MemoryEntry.namespace).limit(settings().memory_batch_size)).all()
        for owner, namespace in scopes:
            if time.monotonic() >= deadline:
                break
            consolidate(session, Scope(owner, namespace))
        return result
