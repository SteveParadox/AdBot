"""Review recovery efficiency on four held-out-of-teaching records.

Compare candidate and owner-approved versions on two sibling site IDs. Each
site sees the same teachers and the same subsequent sequence. Alternate which
site goes first. Execution remains sequential on a single private loopback.
"""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import threading
import time
from unittest.mock import patch

from lifecycle import publication_audit
import probe

TARGETS = (
    dict(subject="Verdant Park", field="Tree count", value="144"),
    dict(subject="Meadow Works", field="Gate number", value="B72"),
    dict(subject="Glade Museum", field="Opening date", value="2024-04-15"),
    dict(subject="Dawn Basin", field="Width", value="68 m"),
)
BUDGETS = ((20, 12), (2, 2))


@contextmanager
def metering():
    """Count SQL statements and elapsed time inside recovery controls only."""
    from sqlalchemy import event
    from app.db import engine
    from app.cognition.skills import recovery_runtime as runtime

    state = threading.local()
    records = []

    def count(*args):
        if hasattr(state, "count"):
            state.count += 1

    def wrap(func):
        def measure(*args, **kwargs):
            state.count = 0
            start, cpu = time.perf_counter_ns(), time.thread_time_ns()
            try:
                result = func(*args, **kwargs)
            finally:
                end_cpu = time.thread_time_ns()
                end = time.perf_counter_ns()
                records.append(dict(function=func.__name__, statements=state.count,
                                    cpu_ms=round((end_cpu - cpu) / 1e6, 3),
                                    elapsed_ms=round((end - start) / 1e6, 3)))
                del state.count
            return result
        return measure

    event.listen(engine, "before_cursor_execute", count)
    try:
        with (patch.object(runtime, "propose", wrap(runtime.propose)),
              patch.object(runtime.Selection, "recheck", wrap(runtime.Selection.recheck))):
            yield records
    finally:
        event.remove(engine, "before_cursor_execute", count)


async def run(client, emit, baseline):
    if baseline:
        raise RuntimeError("This comparison requires candidate and approval")
    import recovery_transfer_probe as harness
    from app.db import AgentStep, AgentTask, Job, Session
    from sqlalchemy import select

    emit(dict(paired_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    async with harness.loopback() as web:
        sites = {arm: harness.register(client, web) for arm in ("candidate", "approved")}
        for arm, site in sites.items():
            for i, teacher in enumerate(probe.TEACHERS):
                row = await harness.attempt(client, web, site, probe.RECIPE, teacher, f"source-{i}")
                emit(dict(**row, arm=arm))
                probe.reap()
            candidate, = harness.discover(client, site)
            if arm == "approved":
                harness.review(client, candidate, "approve")
        for b, (steps, calls) in enumerate(BUDGETS):
            for i, record in enumerate(TARGETS):
                arms = list(sites)
                if (i + b) % 2:
                    arms.reverse()
                for arm in arms:
                    site = sites[arm]
                    with metering() as readings:
                        row = await harness.attempt(client, web, site, probe.RECIPE, record, "target",
                                                    step_cap=steps, limit=calls)
                    with Session() as session:
                        job = session.scalar(select(Job).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()))
                        history = session.scalars(select(AgentStep).where(
                            AgentStep.job_id == job.id).order_by(AgentStep.number)).all()
                        row.update(cap=steps, arm=arm, control_cost=readings,
                                   dispatched="refresh_dispatched" in job.execution_state,
                                   publication_audit=publication_audit(
                                       job, session.get(AgentTask, job.id), history, record, site, row["calls"]))
                    emit(row)
                    probe.reap()


if __name__ == "__main__":
    probe.run = run
    probe.main()
