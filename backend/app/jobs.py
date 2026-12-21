import hashlib
import json
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from croniter import croniter
from sqlalchemy import delete, select, update, func, or_
from sqlalchemy.orm import aliased
from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import (
    AgentMemory,
    AgentStep,
    AgentTask,
    AutomationControl,
    Frontier,
    Job,
    Lease,
    Schedule,
    Website,
    Workflow,
    emit,
    transaction,
    uid,
    NetworkAssignment,
    WorkerHeartbeat,
)

TERMINAL = {"completed", "failed", "cancelled"}
LEASED = {"running", "paused", "waiting_user"}


def check_capacity(session):
    from .automation import get_policy
    policy=get_policy(session,lock=True)
    if session.scalar(select(func.count()).select_from(Job).where(Job.status=='queued'))>=policy.max_backlog:
        raise ValueError("Queue capacity reached; wait for backlog to drain")


def make_job(session, website: Website, workflow: Workflow | None = None, key=None, priority=0, depends_on=None, dataset_id=None, extract=True):
    payload = {"website_id": website.id, "workflow_id": workflow.id if workflow else None}
    if dataset_id:
        payload['dataset_id'] = dataset_id
    if priority or depends_on:
        payload.update(priority=priority,depends_on=depends_on)
    if depends_on:
        parent=session.get(Job,depends_on)
        if not parent or parent.owner!=website.owner or parent.job_type == "research":
            raise ValueError("Dependency must be an existing job owned by this workspace")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    if key:
        old = session.scalar(select(Job).where(Job.owner == website.owner, Job.idempotency_key == key))
        if old:
            if old.payload_hash != digest:
                raise ValueError("Idempotency key was used for a different request")
            return old
    check_capacity(session)
    snapshot = {
        "base_url": website.base_url,
        "allowed_domains": website.allowed_domains,
        "configuration": website.configuration,
    }
    if workflow:
        if workflow.website_id != website.id or not workflow.enabled:
            raise ValueError("Workflow must be enabled and belong to this website")
        snapshot["workflow"] = workflow.definition
        snapshot["workflow_version"] = workflow.version
    job = Job(
        priority=priority, depends_on=depends_on,
        owner=website.owner,
        website_id=website.id,
        snapshot=snapshot,
        job_type="workflow" if workflow else "crawl",
        idempotency_key=key,
        payload_hash=digest,
    )
    session.add(job)
    session.flush()
    session.add(Frontier(job_id=job.id, discovered_url=website.base_url, normalized_url=website.base_url))
    emit(session, job.id, "queued", "Job queued")
    extraction_id = dataset_id or website.configuration.get('extraction_dataset_id')
    if extraction_id and extract:
        from .extraction.service import snapshot as extraction_snapshot
        extraction_snapshot(session,job,extraction_id)
    return job


def acquire(session, name, token, now, *, deadline=None):
    expiry = now + settings().lease_seconds
    if deadline is not None:
        expiry = min(expiry, deadline)
        if expiry <= now:
            return False
    if session.execute(
        update(Lease)
        .where(Lease.name == name, Lease.expires_at <= now, Lease.token != token)
        .values(token=token, expires_at=expiry)
    ).rowcount:
        return True
    if session.get(Lease, name):
        return False
    try:
        with session.begin_nested():
            session.add(Lease(name=name, token=token, expires_at=expiry))
            session.flush()
        return True
    except IntegrityError:
        return False


def _queue_policy(session):
    from .automation import get_policy

    # A policy read cannot precede a wait behind a concurrent SQLite pause.
    if session.get_bind().dialect.name == "sqlite":
        session.execute(update(AutomationControl).where(AutomationControl.id == 1)
                        .values(revision=AutomationControl.revision))
    return get_policy(session, lock=True)


def _domain_leases(domains):
    # Preserve the claim's conservative lock across subdomains and wildcards.
    return {"domain:" + ".".join(domain.removeprefix("*.").split(".")[-2:]) for domain in domains}


# Contention observations may only defer another attempt in the same queue
# scan. Recheck early releases at least as often as the local idle poll.
_CONTENTION_RECHECK = 0.5
_MAX_BLOCKED_DOMAINS = 256


def _held_until(session, names, token, now):
    """Observe only live, external holders. Ignore our own provisional rows."""
    count, earliest = session.execute(
        select(func.count(), func.min(Lease.expires_at)).where(
            Lease.name.in_(names), Lease.token != token, Lease.expires_at > now
        )
    ).one()
    return min(earliest, now + _CONTENTION_RECHECK) if count == len(names) else 0


def claim():
    token = uid()
    with transaction() as session:
        control = _queue_policy(session)
        if control.paused or control.emergency_stop:
            return None
        now = time.time()
        parent=aliased(Job)
        failed=session.scalars(select(Job).where(Job.status=='queued',select(parent.id).where(parent.id==Job.depends_on,parent.status.in_(['failed','cancelled'])).exists()).limit(200)).all()
        for child in failed:
            child.status='failed'
            child.completed_at=now
            child.error_message='Dependency did not complete successfully'
            emit(session,child.id,'dependency_failed',child.error_message)
        session.flush()
        jobs = session.scalars(
            select(Job)
            .where(Job.status == "queued", Job.cancel_requested.is_(False), Job.pause_requested.is_(False),
                   Job.job_type.not_in(control.disabled),
                   or_(Job.job_type == "research", Job.website_id.not_in(control.disabled_websites)),
                   or_(control.enabled,Job.manual_release.is_(True)),
                   or_(Job.depends_on.is_(None),select(parent.id).where(parent.id==Job.depends_on,parent.status=='completed').exists()))
            .order_by((Job.priority + (now - Job.created_at) / settings().priority_aging_seconds).desc(),Job.created_at)
        ).yield_per(50)
        blocked_domains = {}
        agents_full_until = 0
        agent_slots = tuple(f"agent-slot:{i}" for i in range(settings().max_concurrent_agents))
        for job in jobs:
            now = time.time()
            is_agent = job.job_type == "agent"
            if is_agent and now < agents_full_until:
                continue
            if job.job_type in control.disabled or (not control.enabled and not job.manual_release):
                continue
            if job.depends_on:
                parent=session.get(Job,job.depends_on)
                if not parent or parent.status in {'failed','cancelled'}:
                    job.status='failed'
                    job.completed_at=now
                    job.error_message='Dependency did not complete successfully'
                    emit(session,job.id,'dependency_failed',job.error_message)
                    continue
                if parent.status!='completed':
                    continue
            names = sorted(_domain_leases(job.snapshot["allowed_domains"]))
            if any(now < blocked_domains.get(name, 0) for name in names):
                continue
            if is_agent:
                active, earliest = session.execute(
                    select(func.count(), func.min(Job.lease_until)).where(
                        Job.job_type == "agent", Job.status.in_(LEASED), Job.lease_until > now
                    )
                ).one()
                if active >= len(agent_slots):
                    agents_full_until = min(earliest, now + _CONTENTION_RECHECK)
                    continue
            with session.begin_nested() as savepoint:
                if is_agent and not any(acquire(session, name, token, now) for name in agent_slots):
                    agents_full_until = _held_until(session, agent_slots, token, now)
                    savepoint.rollback()
                    continue
                blocked = next((name for name in names if not acquire(session, name, token, now)), None)
                if blocked is not None:
                    # Only this failed domain can block later candidates. All
                    # other domains and the agent slot will be rolled back.
                    if blocked in blocked_domains or len(blocked_domains) < _MAX_BLOCKED_DOMAINS:
                        blocked_domains[blocked] = _held_until(session, (blocked,), token, now)
                    savepoint.rollback()
                    continue
                slot = next(
                    (i for i in range(min(control.concurrency, settings().max_browser_sessions)) if acquire(session, f"slot:{i}", token, now)), None
                )
                if slot is None:
                    savepoint.rollback()
                    return None
                changed = session.execute(
                    update(Job)
                    .where(Job.id == job.id, Job.status == "queued", Job.cancel_requested.is_(False),
                           Job.pause_requested.is_(False))
                    .values(
                        status="running",
                        lease_token=token,
                        lease_until=now + settings().lease_seconds,
                        started_at=job.started_at or now,
                    )
                ).rowcount
                if not changed or now + settings().lease_seconds <= time.time():
                    savepoint.rollback()
                    continue
                # Only a new queue claim may authorize another runner. Preserve
                # all receipts and checkpoints written since the queue scan.
                if job.execution_state.get("worker_started"):
                    session.refresh(job, attribute_names=["execution_state"])
                    job.execution_state = {k: v for k, v in job.execution_state.items() if k != "worker_started"}
                emit(session, job.id, "started", "Worker acquired job")
                return job.id, token
    return None


def _locked_leases(session, token):
    # Match claim's agent slot, sorted domains and browser slot. A bulk UPDATE
    # can instead lock in physical row order after staggered expiry updates.
    # C collation keeps domain ordering consistent with Python's sorted().
    order = Lease.name.collate("C") if session.get_bind().dialect.name == "postgresql" else Lease.name
    return session.scalars(
        select(Lease).where(Lease.token == token).order_by(order)
        .with_for_update().execution_options(populate_existing=True)
    ).all()


def release_lease(session, job_id, token):
    """Release only this delivery's resources while holding the job lock."""
    if not token:
        return
    session.execute(update(NetworkAssignment).where(
        NetworkAssignment.job_id == job_id, NetworkAssignment.token == token
    ).values(active=False, expires_at=0))
    for lease in _locked_leases(session, token):
        lease.expires_at = 0


def recover_expired():
    from .automation import get_policy

    now = time.time()
    with transaction() as session:
        expired = session.execute(
            select(Job.id, Job.lease_token).where(Job.status.in_(LEASED), Job.lease_until <= now)
        ).all()
    # A contender can need the browser slot of one expired job and the agent
    # slot of another. Never carry the first job's locks into the next one.
    for identifier, previous in expired:
        with transaction() as session:
            if not session.execute(
                update(Job)
                .where(Job.id == identifier, Job.lease_token == previous, Job.lease_until <= now, Job.status.in_(LEASED))
                .values(lease_token=None, lease_until=0)
            ).rowcount:
                continue
            # An in-flight transaction can commit a receipt or cancellation
            # while the conditional ownership update waits on its row lock.
            job = session.get(Job, identifier)
            recovery_limit = get_policy(session).recovery_retries
            release_lease(session, job.id, previous)
            # CLICK cannot safely be replayed after an ambiguous crash.
            unsafe = job.job_type == "workflow" and any(
                s["action"] == "CLICK" for s in job.snapshot["workflow"]["steps"]
            )
            if job.job_type == "agent":
                last = session.scalar(
                    select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number.desc()).limit(1)
                )
                from .agent.effects import interrupted
                unsafe = interrupted(job.execution_state, last)
                if unsafe:
                    job.execution_state = {**job.execution_state, "uncertain_effect": True}
                task = session.get(AgentTask, job.id)
                task.pending_step_id = None
                if last and last.status in {"executing", "waiting_user"}:
                    last.status = "interrupted"
                    last.outcome = {"error": "Worker lease expired before a durable action outcome",
                                    "uncertain_submission": unsafe}
            job.status = (
                "cancelled" if job.cancel_requested else "failed" if unsafe or job.retry_count >= recovery_limit else "queued"
            )
            job.retry_count += 1
            if job.status in TERMINAL:
                if job.job_type == "research":
                    job.execution_state = {k: v for k, v in job.execution_state.items() if k != "research_checkpoint"}
                job.completed_at = now
                # A cancellation supersedes stale retry advice, but it cannot
                # resolve an uncertain side effect or erase its receipt.
                if job.status == "cancelled" and not unsafe:
                    job.error_message = None
                    job.execution_state = {k: v for k, v in job.execution_state.items() if k != "failure"}
                else:
                    from .failures import diagnose
                    job.error_message = (
                        "Worker lease expired with an uncertain external outcome. Manual review required"
                        if unsafe else "Worker recovery limit reached"
                    )
                    failure = diagnose(session, job, job.error_message,
                                       lease_failure="uncertain_submission" if unsafe else "recovery_limit")
                    job.execution_state = {**job.execution_state, "failure": failure}
                if job.job_type == "agent":
                    from .agent.outcomes import receipt_for
                    result = receipt_for(task, job, task.result, publishable=False)
                    job.execution_state = {**job.execution_state, "objective_outcome": result}
            session.execute(
                update(Frontier)
                .where(Frontier.job_id == job.id, Frontier.crawl_status == "visiting")
                .values(crawl_status="pending")
            )
            emit(session, job.id, "recovered", "Expired worker lease recovered", status=job.status)


def _complete_claim(job, leases, require_execution):
    names = {row.name for row in leases}
    execution = "execution:" + job.id
    if (require_execution or job.execution_state.get("worker_started")) and execution not in names:
        return False
    names.discard(execution)
    # Every claim has exactly one browser slot and an agent has a second,
    # independent slot. The number originally allocated survives cap changes.
    required_slots = ("slot:", "agent-slot:") if job.job_type == "agent" else ("slot:",)
    for prefix in required_slots:
        slots = {key for key in names if re.fullmatch(prefix + r"[0-9]+", key)}
        if len(slots) != 1:
            return False
        names -= slots
    return names == _domain_leases(job.snapshot["allowed_domains"])


def _locked_claim(session, job, token, require_execution):
    """Lock in the same order as release_lease, after the caller locks Job."""
    if not token or job.lease_token != token or job.status not in LEASED:
        return None
    network = session.get(NetworkAssignment, job.id, with_for_update=True, populate_existing=True)
    leases = _locked_leases(session, token)
    if not _complete_claim(job, leases, require_execution):
        return None
    # A slot may have passed to a different job during any of the lock waits.
    now = time.time()
    deadlines = [job.lease_until, *(row.expires_at for row in leases)]
    if network is None and job.execution_state.get("network_identity_bound"):
        return None
    if network is not None:
        if network.token == token:
            if not network.active:
                return None
            deadlines.append(network.expires_at)
        elif network.active and network.expires_at > now:
            return None
        else:
            # A recovered identity can await rebinding by the new delivery.
            network = None
    if not all(deadline > now for deadline in deadlines):
        return None
    return min(deadlines), network, leases


def claim_deadline(session, job, token, *, require_execution=True):
    """Earliest live deadline under owned_job(write=True). Never renews a claim."""
    current = _locked_claim(session, job, token, require_execution)
    return current[0] if current else None


def execution_deadline(session, job):
    """Fence new work after owned_job, including the interval between heartbeats.

    Standalone readers can hold the job before a worker starts. A started
    delivery needs its entire execution claim. Check the earliest deadline
    again after lock waits. Settlement of prior work uses only owned_job.
    """
    deadline = job.lease_until
    if job.execution_state.get("worker_started"):
        deadline = claim_deadline(session, job, job.lease_token)
        if deadline is None:
            raise InterruptedError("Worker assignment lost")
    return deadline


def holds_site(session, job):
    """Hold the site's current ownership through the admission transaction."""
    return session.scalar(select(Website.owner).where(Website.id == job.website_id)
                          .with_for_update(read=True)) == job.owner


def admission_deadline(session, job):
    """Research jobs have a separate conversation owner and no website."""
    deadline = execution_deadline(session, job)
    if job.job_type != "research" and not holds_site(session, job):
        raise InterruptedError("Worker site assignment changed")
    if deadline <= time.time():
        raise InterruptedError("Worker assignment expired")
    return deadline


def heartbeat(job_id, token, require_execution=False):
    """Renew a complete, still-live claim in one transaction."""
    with transaction() as session:
        try:
            job = owned_job(session, job_id, token, write=True)
        except InterruptedError:
            return False
        current = _locked_claim(session, job, token, require_execution)
        now = time.time()
        if not current or current[0] <= now:
            # Fence follow-up actions immediately, even if the job row itself
            # had a later deadline than its missing or expired slot.
            job.lease_until = 0
            release_lease(session, job_id, token)
            return False
        _, network, leases = current
        deadline = now + settings().lease_seconds
        job.lease_until = deadline
        if network is not None:
            network.expires_at = deadline
        for row in leases:
            row.expires_at = deadline
        return True


def owned_job(session, job_id, token, *, write=False):
    if not token:
        raise InterruptedError("Worker lease lost")
    if write and session.get_bind().dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE. Acquire its write lock before reading a
        # lease that will guard changes to another row.
        changed = session.execute(update(Job).where(
            Job.id == job_id, Job.lease_token == token, Job.status.in_(LEASED),
        ).values(lease_token=Job.lease_token)).rowcount
        if not changed:
            raise InterruptedError("Worker lease lost")
    # A prior session.get() can otherwise supply stale cached fields even
    # after SELECT FOR UPDATE has waited for a replacement owner to commit.
    job = session.scalar(select(Job).where(Job.id == job_id).with_for_update()
                         .execution_options(populate_existing=True))
    if not job or job.lease_token != token or job.lease_until <= time.time() or job.status not in LEASED:
        raise InterruptedError("Worker lease lost")
    return job


def next_occurrence(expression, timezone, base):
    return croniter(expression, datetime.fromtimestamp(base, ZoneInfo(timezone))).get_next(datetime).timestamp()


def tick(now=None):
    count = 0
    with transaction() as session:
        control = _queue_policy(session)
        now = time.time() if now is None else now
        if not control.enabled or control.paused or control.emergency_stop or 'schedules' in control.disabled:
            return 0
        schedules = session.scalars(
            select(Schedule)
            .where(Schedule.enabled.is_(True), Schedule.next_run_at <= now,Schedule.website_id.not_in(control.disabled_websites))
            .order_by(Schedule.next_run_at)
            .limit(100)
        ).all()
        for item in schedules:
            if session.scalar(select(func.count()).select_from(Job).where(Job.status=="queued"))>=control.max_backlog:
                break
            due = item.next_run_at
            changes = (
                {"next_run_at": next_occurrence(item.cron_expression, item.timezone, now)}
                if item.cron_expression
                else {"enabled": False}
            )
            if not session.execute(
                update(Schedule)
                .where(Schedule.id == item.id, Schedule.next_run_at == due, Schedule.enabled.is_(True))
                .values(**changes)
            ).rowcount:
                continue
            site = session.get(Website, item.website_id)
            workflow = session.get(Workflow, item.workflow_id) if item.workflow_id else None
            if item.workflow_id and (not workflow or not workflow.enabled):
                item.enabled = False
                continue
            from .db import ExtractionSchedule
            binding = session.get(ExtractionSchedule,item.id)
            make_job(session, site, workflow, f"schedule:{item.id}:{due:.6f}",dataset_id=binding.dataset_id if binding else None)
            count += 1
    return count


def cleanup():
    cutoff = time.time() - settings().retention_days * 86400
    with transaction() as session:
        from .extraction.exporter import cleanup as extraction_cleanup
        extraction_cleanup(session)
        session.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.expires_at<time.time()-86400))
        session.execute(delete(Lease).where(Lease.expires_at<time.time()-3600))
        session.execute(delete(AgentMemory).where(AgentMemory.expires_at < time.time()))
        child=aliased(Job)
        retained=select(child.depends_on).where(child.depends_on.is_not(None))
        from .cognition.memory.integration import remove_sources
        old_jobs = session.execute(select(Job.id, Job.owner).where(Job.status.in_(TERMINAL), Job.completed_at < cutoff, Job.id.not_in(retained))).all()
        for owner in sorted({owner for _, owner in old_jobs}):
            remove_sources(session, owner, jobs=[identifier for identifier, actual in old_jobs if actual == owner])
        session.execute(delete(Job).where(Job.status.in_(TERMINAL), Job.completed_at < cutoff,Job.id.not_in(retained)))
        from .db import ResearchConversation, ResearchTask
        session.execute(delete(ResearchConversation).where(
            ResearchConversation.updated_at < cutoff,
            ~select(ResearchTask.job_id).where(ResearchTask.conversation_id == ResearchConversation.id).exists(),
        ))
    root = settings().artifact_dir
    if root.exists():
        for path in list(root.glob("*.png")) + list(root.glob("*.bin")):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
