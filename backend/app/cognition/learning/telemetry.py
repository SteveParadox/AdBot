"""Opt-in numeric observations from native durable terminal jobs.

No raw objective, prompt, browser trace, model response, cookie or error text.
"""
import time
from math import isfinite

from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert

from ...db import AgentTask, Job
from .registry import _lock, consent, observations

TERMINAL = {"completed", "failed", "cancelled"}


def collect_terminal(session, owner, job_id, *, retention_days):
    """Separate best-effort transaction, never part of native job finalization."""
    if session.get_bind().dialect.name != "postgresql":
        return False
    if type(retention_days) is not int or retention_days < 1:
        raise ValueError("Invalid retention")
    _lock(session, owner)
    granted_at = session.execute(select(consent.c.granted_at).where(
        consent.c.owner == owner)).scalar_one_or_none()
    if granted_at is None:
        return False
    job = session.scalar(select(Job).where(Job.id == job_id, Job.owner == owner))
    if job is None or job.status not in TERMINAL or job.completed_at is None:
        return False
    if job.job_type != "agent" or job.started_at is None or job.started_at < granted_at:
        return False
    task = session.get(AgentTask, job_id)
    if task is None:
        return False
    now = time.time()
    cutoff = now - retention_days * 86400
    session.execute(delete(observations).where(observations.c.owner == owner,
                    observations.c.created_at < cutoff))
    timestamps = (granted_at, job.started_at, job.completed_at, now)
    if (any(type(value) not in (int, float) or not isfinite(value)
            for value in timestamps)
            or not granted_at <= job.started_at <= job.completed_at <= now
            or job.completed_at < cutoff):
        return False
    counters = (task.prompt_tokens, task.completion_tokens, task.model_calls)
    if any(type(value) is not int or value < 0 for value in counters):
        return False
    latency_ms = (job.completed_at - job.started_at) * 1000
    if not isfinite(latency_ms):
        return False
    metrics = {"status": job.status, "input_tokens": task.prompt_tokens,
               "output_tokens": task.completion_tokens,
               "model_calls": task.model_calls, "latency_ms": latency_ms}
    session.execute(insert(observations).values(owner=owner, job_id=job_id, metrics=metrics,
                    created_at=job.completed_at).on_conflict_do_nothing())
    return True
