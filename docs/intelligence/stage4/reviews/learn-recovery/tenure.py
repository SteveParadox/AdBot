"""Review survival of a pinned proof across newer worker episodes and erasure."""
import hashlib
from pathlib import Path

from lifecycle import publication_audit
import paired_efficiency
import probe

NEWER = (*paired_efficiency.TARGETS,
         dict(subject="Cliffside Lodge", field="Room number", value="J62"),
         dict(subject="Quill Valley", field="Length", value="648 m"),
         dict(subject="Valerian Works", field="Tower count", value="92"),
         dict(subject="Ginkgo Mill", field="Height", value="71 m"),
         dict(subject="Waterleaf Hall", field="Capacity", value="214"))


async def run(client, emit, baseline):
    if baseline:
        raise RuntimeError("This review requires owner approval")
    import recovery_transfer_probe as harness
    from app.cognition.skills import registry
    from app.db import AgentStep, AgentTask, Job, MemoryEntry, Session
    from sqlalchemy import select

    emit(dict(tenure_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    async with harness.loopback() as web:
        site = harness.register(client, web)
        retained = []

        async def attempt(phase, record, limit=12):
            row = await harness.attempt(client, web, site, probe.RECIPE, record, phase, limit=limit)
            with Session() as session:
                job = session.scalar(select(Job).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()))
                history = session.scalars(select(AgentStep).where(
                    AgentStep.job_id == job.id).order_by(AgentStep.number)).all()
                entries = list(session.execute(registry._source(job.owner).where(
                    Job.website_id == job.website_id, AgentTask.model_calls == 3,
                    MemoryEntry.usefulness >= 0).with_only_columns(Job.id, MemoryEntry.id).order_by(
                    Job.completed_at.desc(), Job.id, MemoryEntry.id)))
                if phase == "source-0":
                    retained.append(next(mid for jid, mid in entries if jid == job.id))
                ranks = [i for i, (_, mid) in enumerate(entries, 1) if mid == retained[0]]
                row.update(dispatched="refresh_dispatched" in job.execution_state,
                           counted="refresh_counted" in job.execution_state,
                           live_peer_rank=ranks[0] if ranks else None,
                           publication_audit=publication_audit(
                               job, session.get(AgentTask, job.id), history, record, site, row["calls"]),
                           registry=[{k: v.get(k) for k in ("compatible", "state", "uses", "unavailable_reason")}
                                     for v in harness.discover(client, site)])
            emit(row)
            probe.reap()

        for index, teacher in enumerate(probe.TEACHERS):
            await attempt(f"source-{index}", teacher)
        candidate, = harness.discover(client, site)
        harness.review(client, candidate, "approve")
        for record in NEWER:
            await attempt("newer", record)
        await attempt("after-nine", probe.TARGET, limit=2)
        response = client.delete("/api/memory/v1/memories/" + retained[0], params={"namespace": site["id"]})
        emit(dict(check="peer-deleted", status=response.status_code))
        await attempt("after-delete", probe.TARGET, limit=2)


if __name__ == "__main__":
    probe.run = run
    probe.main()
