"""Does the reviewed observation preserve a longer route at a tight step cap?

An identical origin, status and first link once led to a passive update. A
later user can reach the record only through a nested landing page. Use the
same deterministic link-following model and unchanged browser controls on
both sides of explicit approval. The detail page is the *final* address in
both the existing grader and the additional publication check.
"""
import hashlib
from pathlib import Path
from unittest.mock import patch

from lifecycle import publication_audit
import probe


async def exercise(client, emit, baseline):
    import recovery_transfer_probe as harness
    from app.db import AgentStep, AgentTask, Job, Session
    from sqlalchemy import select

    emit(dict(multihop_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    async with harness.loopback() as web:
        site = harness.register(client, web)
        original = harness.site_content

        def nested(cohort, record, case):
            pages = original(cohort, record, case)
            start = pages["/reference"]
            pages["/reference"] = start.replace("/reference/detail", "/reference/index")
            if case == "redirect":
                pages["/reference/index"] = start.replace("Reference service", "Index")
            else:
                pages["/reference/index"] = "<title>Help</title><main>Help</main>"
            return pages

        with patch.object(harness, "site_content", nested):
            for i, teacher in enumerate(probe.TEACHERS):
                emit(await harness.attempt(client, web, site, probe.RECIPE, teacher, f"source-{i}"))
                probe.reap()
            for phase in (["pre-feature"] if baseline else ["pending", "approved"]):
                if phase == "approved":
                    version, = harness.discover(client, site)
                    harness.review(client, version, "approve")
                for steps in (3, 4):
                    row = await harness.attempt(client, web, site, probe.RECIPE, probe.TARGET,
                                                phase, step_cap=steps, prefer_link=True, case="redirect")
                    with Session() as session:
                        job = session.scalar(select(Job).where(Job.website_id == site["id"]).order_by(Job.created_at.desc()))
                        events = session.scalars(select(AgentStep).where(
                            AgentStep.job_id == job.id).order_by(AgentStep.number)).all()
                        row.update(cap=steps, dispatched="refresh_dispatched" in job.execution_state,
                                   counted="refresh_counted" in job.execution_state,
                                   publication_audit=publication_audit(
                                       job, session.get(AgentTask, job.id), events, probe.TARGET,
                                       {"base_url": site["base_url"] + "/detail"}, row["calls"]))
                    emit(row)
                    probe.reap()


if __name__ == "__main__":
    probe.run = exercise
    probe.main()
