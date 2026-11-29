"""Attach retention and crash reconciliation to native scheduled maintenance."""
import time
from sqlalchemy import delete, select
from ..db import Job
from .tables import Budget, CacheEntry, Document, Event, Reservation


def cleanup(session, cutoff):
    now = time.time()
    for document in session.scalars(select(Document).where(Document.expires_at < now).limit(500)):
        job = session.get(Job, document.job_id)
        if job:
            job.cancel_requested = True
        session.delete(document)
    session.execute(delete(CacheEntry).where(CacheEntry.expires_at < now))
    session.execute(delete(Event).where(Event.created_at < cutoff))
    for reservation in session.scalars(select(Reservation).where(
            Reservation.status == 'pending', Reservation.created_at < now-600).limit(1000)):
        job = session.get(Job, reservation.task_id) if reservation.task_id else None
        if job and job.status in {'completed', 'failed', 'cancelled'}:
            reservation.status = 'uncertain'
    session.execute(delete(Reservation).where(Reservation.status != 'pending', Reservation.created_at < cutoff))
    session.execute(delete(Budget).where(Budget.window > 0, Budget.window < int(cutoff//86400)))
