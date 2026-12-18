"""Transitions, deletion, restore, late revocation and lease interruption.

Each trial uses Chromium and a fresh AgentTask. Work stays in the same
temporary SQLite database so reviewed versions can retain actual history.
"""
from contextlib import ExitStack
import hashlib
from pathlib import Path
import time
from unittest.mock import patch

import probe


def publication_audit(job, task, steps, record, site, calls):
    """Check every published literal against the evidence step the worker actually cited.

    A rejected proposal can cause a fresh pre-action observation at step two.
    Retain the original harness grade unchanged as a separate measure.
    """
    from app.agent.claim_review import publishable

    if job.status != "completed":
        return None
    output = task.result
    expected = record["field"] + ": " + record["value"]
    objective = f"What is the {record['field'].lower()} of {record['subject']}?"
    reference, = output["evidence"]
    claim, = output["claims"]
    source = next(s for s in steps if s.id == reference["step_id"])
    page = source.observation if source == steps[-1] else source.outcome.get("evidence_observation", {})
    evidence = [reference["id"]]
    checks = output["verification"]["checks"]
    details = {
        "source_succeeded": source.status == "succeeded",
        "subject": record["subject"] == page.get("title") == steps[-1].observation.get("title"),
        "destination": site["base_url"] == page.get("url") == reference["url"],
        "literal": expected == reference["quote"] and expected in steps[-1].observation["text"].splitlines(),
        "offered_once": sum(x["quote"] == expected for x in page.get("research_chunks", ())) == 1,
        "claim": claim == {"text": expected, "evidence_ids": evidence},
        "verified": reference["verification_status"] == "verified" and output["verification"]["complete"] is True,
        "criteria": len(checks) == 2 and {c["criterion"] for c in checks} == {objective, "Claim 1: " + expected}
                    and all(c.get("met") is True and c["evidence_ids"] == evidence for c in checks),
        "separate_verifier": calls[-2:] == ["synthesize", "verify"] and calls.count("verify") == 1,
        "terminal": steps[-1].status == "succeeded" and steps[-1].decision["decision"] == "COMPLETE"
                    and job.execution_state["objective_outcome"]["outcome"] == "verified_complete",
        "receipt": publishable(output, task.memory, require_receipt=True),
    }
    return {"citation_step": source.number, "verified": all(details.values()), "checks": details}


async def exercise(client, emit, baseline):
    if baseline:
        raise RuntimeError("This probe requires an implementation revision")
    import recovery_transfer_probe as harness
    from sqlalchemy import select
    from app.agent.controller import Controller
    from app.agent.runner import AgentRunner
    from app.cognition.memory.integration import task_outcome
    from app.cognition.skills import registry
    from app.db import AgentStep, AgentTask, Job, MemoryEntry, MemoryTombstone, Session, transaction
    from app.jobs import recover_expired

    emit(dict(lifecycle_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    async with harness.loopback() as web:
        site = harness.register(client, web)
        other = harness.register(client, web)
        history = {}

        def newest(session, website):
            return session.scalar(select(Job).where(Job.website_id == website["id"]).order_by(Job.created_at.desc()))

        def snapshot():
            return [{key: row.get(key) for key in ("state", "revision", "uses", "compatible", "unavailable_reason",
                                                   "version")} for row in harness.discover(client, site)]

        def state(version):
            return next(v for v in harness.discover(client, site) if v["version"] == version)

        async def trial(phase, record=probe.TARGET, *, scope=site, before=None, event=None,
                        case="fresh", limit=2, memory=True):
            original = AgentRunner.review
            observe = Controller.observe
            execute = harness.execute
            events = []
            seen = 0

            async def intercept(runner, step_id, decision, controller, observation):
                result = await original(runner, step_id, decision, controller, observation)
                with Session() as session:
                    pending = "refresh_proposed" in session.get(Job, runner.id).execution_state
                if before and pending and not events:
                    before(runner.id)
                    events.append("pre_dispatch")
                return result

            async def measure(controller, **kwargs):
                nonlocal seen
                seen += 1
                observed = await observe(controller, **kwargs)
                if event == "reload" and seen == 1:
                    await controller.page.reload()
                    events.append("reload")
                if event == "lose_lease" and seen == 2:
                    with transaction() as session:
                        job = newest(session, scope)
                        if "refresh_dispatched" in job.execution_state:
                            job.lease_until = time.time() - 1
                            events.append("post_dispatch_expiry")
                    recover_expired()
                return observed

            async def deliver(identifier, token):
                await execute(identifier, token)
                if "post_dispatch_expiry" in events:
                    with Session() as session:
                        if session.get(Job, identifier).status != "queued":
                            raise RuntimeError("Expected expired job to be queued")
                    retry = harness.claim()
                    if not retry or retry[0] != identifier:
                        raise RuntimeError("Lost recovered job")
                    events.append("redelivered")
                    await execute(*retry)

            with ExitStack() as stack:
                for obj, attr, func in ((AgentRunner, "review", intercept), (Controller, "observe", measure),
                                        (harness, "execute", deliver)):
                    stack.enter_context(patch.object(obj, attr, func))
                result = await harness.attempt(client, web, scope, probe.RECIPE, record, phase, case=case, limit=limit,
                                                memory=memory)
            with Session() as session:
                job = newest(session, scope)
                episode = session.scalar(select(MemoryEntry).where(
                    MemoryEntry.source_job_id == job.id, MemoryEntry.category == "episodic"))
                steps = session.scalars(select(AgentStep).where(
                    AgentStep.job_id == job.id).order_by(AgentStep.number)).all()
                history[phase] = (job.id, episode.id if episode else None)
                result["publication_audit"] = publication_audit(
                    job, session.get(AgentTask, job.id), steps, record, scope, result["calls"])
                result.update(scope="same" if scope is site else "other", retries=job.retry_count,
                              events=events, registry=snapshot(), step_status=[s.status for s in steps],
                              same_document=[s.outcome.get("same_document") for s in steps],
                              episode_strategy=episode.properties.get("strategy") if episode else None,
                              episode_version=episode.properties.get("refresh_version") if episode else None,
                              external_effects=len(job.execution_state.get("effect_ledger", {})),
                              stamps=[k for k in ("refresh_proposed", "refresh_dispatched", "refresh_counted")
                                      if k in job.execution_state])
            emit(result)
            probe.reap()

        def op(label, version, action, *, ack=True):
            response = client.post(f"{harness.SKILLS}/{version['id']}/review", json=dict(
                digest=version["digest"], revision=version["revision"], action=action, acknowledge_recovery=ack))
            emit(dict(operation=label, http=response.status_code, registry=snapshot()))

        def feedback(teacher, rating):
            url = "/api/memory/v1/memories/" + history[teacher][1]
            params = dict(namespace=site["id"])
            current = client.get(url, params=params).json()
            resp = client.put(url + "/feedback", params=params, json=dict(revision=current["revision"], helpful=rating))
            emit(dict(operation=teacher + ("-down" if rating is False else "-clear"),
                      http=resp.status_code, registry=snapshot()))

        def replay(label):
            jid, _ = history[label]
            with transaction() as session:
                job, task = session.get(Job, jid), session.get(AgentTask, jid)
                task_outcome(session, job, task.objective, task.result)
                session.flush()
            with Session() as session:
                episodes = session.scalars(select(MemoryEntry).where(
                    MemoryEntry.source_job_id == jid, MemoryEntry.category == "episodic")).all()
                emit(dict(operation="replay-" + label, episodes=len(episodes), registry=snapshot()))

        def forget(teacher):
            url = "/api/memory/v1/memories/" + history[teacher][1]
            response = client.delete(url, params=dict(namespace=site["id"]))
            with Session() as session:
                old = history[teacher][1]
                deleted = session.get(MemoryEntry, old) is None
                tombstones = session.scalars(select(MemoryTombstone).where(MemoryTombstone.memory_id == old)).all()
            emit(dict(operation="delete-" + teacher, http=response.status_code, deleted=deleted,
                      tombstones=len(tombstones), registry=snapshot()))

        await trial("reload", dict(subject="Sequoia River", field="Length", value="41 m"),
                    event="reload", limit=12)
        await trial("peer", probe.TEACHERS[0], limit=12)
        await trial("primary", probe.TEACHERS[1], limit=12)
        first, = harness.discover(client, site)
        sibling = client.post(harness.SKILLS + "/from-task", json=dict(job_id=history["peer"][0]))
        emit(dict(operation="explicit-second", http=sibling.status_code, registry=snapshot()))
        second = sibling.json()
        op("approve-first", first, "approve")
        op("stale-sibling", second, "approve")
        op("replace", state(second["version"]), "approve")
        op("stale-rollback", first, "rollback")
        op("rollback-no-ack", state(first["version"]), "rollback", ack=False)
        op("rollback", state(first["version"]), "rollback")
        await trial("after-rollback")
        replay("after-rollback")
        replay("after-rollback")
        post = client.post(harness.SKILLS + "/from-task", json=dict(job_id=history["after-rollback"][0]))
        emit(dict(operation="self-teach", http=post.status_code, registry=snapshot()))
        await trial("other-site", scope=other)
        await trial("opt-out", memory=False)
        await trial("one-admission", limit=1)
        await trial("citation-rejected", case="bad_citation")
        await trial("unchanged-page", case="stalled")
        await trial("recovery-lease", event="lose_lease")
        await trial("cancel", before=lambda jid: client.post(f"/api/jobs/{jid}/cancel").raise_for_status())
        await trial("peer-revoked", before=lambda _: feedback("peer", False))
        await trial("peer-unavailable")
        feedback("peer", None)
        with transaction() as session:
            registry.quarantine_restored(session)
        await trial("restore")
        op("restore-approve", state(first["version"]), "approve")
        await trial("retire", before=lambda _: op("retire-first", state(first["version"]), "retire"))
        await trial("retired")
        op("retired-cannot-approve", state(first["version"]), "approve")
        op("approve-other", state(second["version"]), "approve")
        await trial("delete-corroborator", before=lambda _: forget("primary"))
        replay("primary")
        await trial("deleted")
        forget("peer")
        replay("peer")


if __name__ == "__main__":
    probe.run = exercise
    probe.main()
