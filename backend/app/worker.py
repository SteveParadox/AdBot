import asyncio
import json
import logging
import signal
import threading
import time

from sqlalchemy import update, select
from sqlalchemy.exc import SQLAlchemyError

from .browser import BrowserCrashed, Runner
from .config import settings
from .concurrency import IOExecutor, active_io, database_call, finish_after_cancellation
from .resources import ResourceMonitor, pressured
from .privacy import install_redaction
from .outbound import manager
from .agent import publication
from .db import Session, AgentStep, AgentTask, Frontier, emit, transaction
from .jobs import acquire, claim, claim_deadline, heartbeat, owned_job, recover_expired, release_lease

logging.basicConfig(level=logging.INFO, format="%(message)s")
install_redaction()
logger = logging.getLogger("adbot.worker")


class _StopBeforeCommit(Exception):
    """The SQL publication rolled back before acknowledging a worker stop."""


async def _settle(pending, *, stop=None):
    """Return an owned operation's one result and whether shutdown interrupted the wait."""
    try:
        return await asyncio.shield(pending), False
    except asyncio.CancelledError:
        if stop is not None:
            stop.set()
        return await finish_after_cancellation(pending), True


async def execute(job_id, token, io=None, *, retire=False):
    if io is None:
        async with IOExecutor(settings().max_io_threads) as owned_io:
            return await execute(job_id, token, owned_io, retire=retire)
    binding = active_io.set(io)
    try:
        return await _execute(job_id, token, retire=retire)
    finally:
        active_io.reset(binding)


async def _execute(job_id, token, *, retire=False):
    def ready(session, job):
        deadline = claim_deadline(session, job, token)
        if deadline is not None:
            return deadline
        job.lease_until = 0
        release_lease(session, job_id, token)
        return None

    def initialize():
        with transaction() as session:
            job = owned_job(session, job_id, token, write=True)
            kind = job.job_type
            # Claiming a job and starting its runner are separate boundaries.
            # An expired or lost execution row cannot authorize a second start.
            if job.execution_state.get("worker_started"):
                return None
            if not acquire(session, "execution:" + job_id, token, time.time(), deadline=job.lease_until):
                return None
            if not ready(session, job):
                return None
            job.execution_state = {**job.execution_state, "worker_started": True}
        try:
            if kind == 'export':
                from .extraction.exporter import ExportRunner
                runner = ExportRunner(job_id,token)
            elif kind == "research":
                from .research.runner import ResearchRunner
                runner = ResearchRunner(job_id, token)
            elif kind == "agent":
                from .agent.runner import AgentRunner

                runner = AgentRunner(job_id, token)
            else:
                runner = Runner(job_id, token)
        except Exception:
            with transaction() as session:
                job = owned_job(session, job_id, token, write=True)
                if not ready(session, job):
                    return None
                job.status, job.completed_at = "failed", time.time()
                job.error_message = "Job initialization failed; inspect configuration and encrypted session key"
                job.lease_until = 0
                from .failures import diagnose
                job.execution_state = {**job.execution_state, "failure": diagnose(session, job, job.error_message)}
                if kind == "research":
                    job.execution_state = {k: v for k, v in job.execution_state.items() if k != "research_checkpoint"}
                emit(session, job_id, "failed", job.error_message)
                release_lease(session, job_id, token)
            return None
        with transaction() as session:
            job = owned_job(session, job_id, token, write=True)
            if not ready(session, job):
                return None
            # Redelivery, initialization and the pause gate spend the same
            # wall-clock budget. Never give an overdue job a fresh slice.
            deadline = job.started_at + runner.cfg["max_duration_seconds"]
            model = publication.TASK_MODELS.get(kind)
            authority = publication.Authority.bind(job, session.get(model, job.id), runner) if model else None
        return runner, kind, deadline, authority

    # Cancellation can arrive after claiming the execution slot but before
    # the initializer returns. Retire that lease without starting the runner.
    initialized, stopping = await _settle(asyncio.create_task(database_call(initialize)))
    if initialized is None:
        return
    runner, kind, deadline, authority = initialized
    # A pause, cancellation or emergency stop may have arrived after claim.
    # Let the existing monitor validate ownership and controls before run()
    # can open a browser, send a request or write an artifact.
    runner.gate.clear()

    async def dispatch():
        await runner.gate.wait()
        if time.time() >= deadline:
            raise TimeoutError
        await runner.run()

    last_beat = 0

    async def maintain_lease():
        nonlocal last_beat
        if time.monotonic() - last_beat >= 10:
            if not await database_call(heartbeat, job_id, token, True):
                raise InterruptedError("Worker lease lost")
            last_beat = time.monotonic()

    async def watch(browser_task):
        while not browser_task.done():
            await maintain_lease()
            def control_state():
                with Session() as session:
                    job = owned_job(session, job_id, token)
                    from .automation import get_policy
                    control = get_policy(session)
                    if job.cancel_requested or control.emergency_stop or kind in control.disabled or job.website_id in control.disabled_websites:
                        return "cancel", job.status
                    if job.pause_requested or control.paused:
                        desired = "paused"
                    elif kind == "agent":
                        desired = "waiting_user" if session.get(AgentTask, job_id).pending_step_id else "running"
                    else:
                        desired = "running"
                    return desired, job.status
            control, previous_status = await database_call(control_state)
            if control == "cancel":
                raise asyncio.CancelledError()
            # The observable paused state is an acknowledgement that the gate is
            # already closed. Never publish it from the IO thread beforehand.
            if control == "paused":
                runner.gate.clear()
            if previous_status != control:
                def publish_control():
                    with transaction() as session:
                        job = owned_job(session, job_id, token, write=True)
                        if kind == "agent" and control != "paused":
                            # The approval can have been consumed while the
                            # monitor yielded between reading and publishing.
                            waiting = session.get(AgentTask, job_id).pending_step_id
                            if (control == "waiting_user") != bool(waiting) or job.pause_requested:
                                return
                        if job.status == previous_status:
                            job.status = control
                            emit(session, job_id, control, "Execution state updated")
                await database_call(publish_control)
            if control != "paused":
                runner.gate.set()
            await asyncio.sleep(0.25)

    children = []
    status, error = "completed", None
    failure_exception = None
    try:
        if stopping or retire:
            raise asyncio.CancelledError
        budget = deadline - time.time()
        if budget <= 0:
            raise TimeoutError
        browser_task = asyncio.create_task(dispatch())
        children.append(browser_task)
        children.append(asyncio.create_task(watch(browser_task)))
        async with asyncio.timeout(budget):
            done, _ = await asyncio.wait(children, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
    except asyncio.CancelledError:
        status = "cancelled"
    except InterruptedError:
        # A cancelled approval can interrupt the runner before the watcher
        # polls. Re-enter the ownership fence before deciding the outcome.
        if kind in {"agent", "export"}:
            status, error = "failed", f"{kind.title()} execution interrupted"
        else:
            status = None
    except TimeoutError:
        status, error = "failed", "Session duration limit exceeded"
    except BrowserCrashed:
        status, error = "retry_browser", "Browser disconnected unexpectedly"
    except Exception as exc:
        failure_exception = exc
        status, error = (
            "failed",
            str(exc)[:500] if isinstance(exc, (ValueError, RuntimeError, AssertionError)) else type(exc).__name__,
        )
    finally:
        for child in children:
            child.cancel()
        if children:
            # A second stop must not abandon specialist cleanup or skip the
            # final transaction while the original worker still owns the job.
            _, stopping = await _settle(asyncio.gather(*children, return_exceptions=True))
            if stopping:
                status = "cancelled"
        publication_denied = False
        stop = threading.Event()

        def finalize():
            nonlocal status, error
            with transaction() as session:
                if status:
                    publication.lock_controls(session)
                try:
                    job = owned_job(session, job_id, token, write=True)
                except InterruptedError:
                    return
                lease_until = job.lease_until
                limit = min(deadline, job.started_at + runner.cfg["max_duration_seconds"])
                if status and job and job.lease_token == token and job.lease_until > time.time():
                    withheld = False
                    if status in {"completed", "retry_browser"} and (time.time() >= limit or publication_denied):
                        status, error = "failed", "Session duration limit exceeded"
                    if authority:
                        if stop.is_set():
                            status = "cancelled"
                        task = session.get(publication.TASK_MODELS[kind], job_id, with_for_update=True)
                        override = authority.gate(session, job, task, runner, status)
                        if publication_denied and override != "cancelled":
                            override = "failed"
                        # A denied task never releases output. For all other
                        # outcomes, check every allocated slot and assignment
                        # after waiting for current policy, task and site locks.
                        if override not in {"failed", "cancelled"}:
                            lease_until = ready(session, job)
                            if lease_until is None:
                                status = None
                                return
                        if override == "paused":
                            if job.status != "paused":
                                job.status = "paused"
                                emit(session, job_id, "paused", "Publication paused")
                            publication.commit_fence(session, lease_until, runner.deadline)
                            return True
                        if override:
                            withheld = True
                            if task is not None:
                                task.result = {}
                            status = override
                            error = (None if status == "cancelled"
                                     else f"{kind.title()} publication authority changed or expired")
                    elif status == "completed":
                        from .automation import get_policy
                        from .jobs import holds_site
                        policy = get_policy(session)
                        if (stop.is_set() or job.cancel_requested or policy.emergency_stop
                                or kind in policy.disabled or job.website_id in policy.disabled_websites):
                            status, error = "cancelled", None
                        elif job.job_type != kind or not holds_site(session, job):
                            status, error = "failed", "Job publication authority changed"
                        elif (lease_until := ready(session, job)) is None:
                            status = None
                            return
                        elif job.pause_requested or policy.paused:
                            if job.status != "paused":
                                job.status = "paused"
                                emit(session, job_id, "paused", "Publication paused")
                            publication.commit_fence(session, lease_until, limit)
                            return True
                        elif kind == "export":
                            from .extraction.exporter import published
                            if not published(session, job):
                                status, error = "failed", "Export receipt could not be verified"
                    if error:
                        from .failures import diagnose
                        diagnostic = diagnose(session, job, error, failure_exception)
                        job.execution_state = {**job.execution_state, "failure": diagnostic}
                    if status == "retry_browser":
                        safe = job.job_type == "crawl"
                        if kind == "agent":
                            last = session.scalar(
                                select(AgentStep)
                                .where(AgentStep.job_id == job_id)
                                .order_by(AgentStep.number.desc())
                                .limit(1)
                            )
                            from .agent.effects import interrupted
                            safe = not interrupted(job.execution_state, last)
                            if not safe:
                                job.execution_state = {**job.execution_state, "uncertain_effect": True}
                            if safe and last and last.status in {"observed", "executing"}:
                                last.status, last.outcome = (
                                    "interrupted",
                                    {"error": "Browser disconnected; read-only task will replan"},
                                )
                            session.get(AgentTask, job_id).pending_step_id = None
                        from .automation import get_policy
                        status = "queued" if safe and job.retry_count < min(runner.cfg["retries"],get_policy(session).recovery_retries) else "failed"
                        job.retry_count += 1
                        if status == "queued":
                            session.execute(
                                update(Frontier)
                                .where(Frontier.job_id == job_id, Frontier.crawl_status == "visiting")
                                .values(crawl_status="pending")
                            )
                    if error:
                        job.execution_state = {**job.execution_state, "failure": {**job.execution_state["failure"], "automatic_retry_scheduled": status == "queued" and not job.cancel_requested}}
                    job.status = "cancelled" if job.cancel_requested else status
                    if kind == "agent" and job.status in {"completed", "failed"} and not withheld:
                        from .agent.reports import confirm_delivery

                        task = session.get(AgentTask, job_id)
                        if not confirm_delivery(session, job, task, complete=job.status == "completed"):
                            from .failures import diagnose

                            withheld = True
                            job.status = status = "failed"
                            error = "The report no longer agrees with the recorded observations"
                            job.execution_state = {**job.execution_state, "failure": diagnose(session, job, error)}
                    if kind == "agent" and job.status == "completed":
                        result = getattr(runner, "verified_result", None)
                        from .agent.claim_review import publishable
                        from .agent import landing
                        from .agent.effects import interrupted, check_receipts
                        from .agent.outcomes import receipt_for
                        task = session.get(AgentTask, job_id)
                        last = session.scalar(
                            select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number.desc()).limit(1)
                        )
                        if interrupted(job.execution_state, last):
                            job.execution_state = {**job.execution_state, "uncertain_effect": True}
                        from .agent.adaptive.contract import bound as adaptive_bound
                        if adaptive_bound(job, task):
                            # This read-only route requires an empty effect ledger.
                            # receipt_for replays SQL observations and every branch.
                            confirmed = bool(result) and not job.execution_state.get("effect_ledger")
                        else:
                            confirmed = (check_receipts(session, job, task)
                                         and landing.current(session, task, result)
                                         and publishable(result, task.memory, require_receipt=True))
                        adjudication = receipt_for(task, job, result, publishable=confirmed)
                        job.execution_state = {**job.execution_state, "objective_outcome": adjudication}
                        if not confirmed or adjudication["outcome"] != "verified_complete":
                            job.status = "failed"
                            status, error = "failed", "Agent stopped without a durable verified result"
                            from .failures import diagnose
                            job.execution_state = {**job.execution_state, "failure": diagnose(session, job, error)}
                        else:
                            task.result = result
                            if authority.memory_enabled:
                                from .agent.memory import save_memory
                                save_memory(session, job, task)
                            emit(session, job_id, "goal_verified", "Objective verified against collected evidence",
                                 claims=len(result["claims"]))
                    if kind == "research" and job.status == "completed":
                        runner.persist(session)
                    if kind == "research" and job.status in {"completed", "failed", "cancelled"}:
                        job.execution_state = {k: v for k, v in job.execution_state.items() if k != "research_checkpoint"}
                    if kind == "agent" and job.status in {"failed", "cancelled"} and not withheld:
                        task = session.get(AgentTask, job_id)
                        directory = task.memory.get("directory", {})
                        captured = task.memory.get("structured_capture")
                        from .agent.adaptive.contract import bound as adaptive_bound
                        if adaptive_bound(job, task):
                            # The scoped verifier owns this projection. Neither
                            # legacy partial path may promote an unverified row.
                            task.result = (getattr(runner, "inventory_partial", None)
                                           if job.status == "failed" else None)
                        elif task.memory.get("research_partial"):
                            from .agent.partial_review import public_partial
                            from .agent.qualification import consistent

                            partial = public_partial(task)
                            task.result = (partial if not partial.get("structured_records")
                                           or consistent(task.objective, task.memory, partial) else None)
                        elif captured and (task.memory.get("execution_route") or {}).get("name") != "enumeration":
                            task.result = {
                                "strategy": "structured_discovery", "partial": True, "claims": [],
                                "structured_records": list(captured["records"].values()),
                                "evidence": task.memory.get("evidence", []),
                                "verification": {"complete": False, "explanation": error or "Structured discovery stopped before verification"},
                            }
                        elif directory.get("entity") or directory.get("pages"):
                            from .agent.directory import directory_result
                            task.result = directory_result(directory, error or "Directory collection stopped before verification")
                            emit(session, job_id, "agent_partial_result", "Directory evidence preserved",
                                 records=task.result["directory"]["unique_records"])
                    job.completed_at = None if job.status == "queued" else time.time()
                    if not error and job.status == "completed":
                        job.execution_state = {k: v for k, v in job.execution_state.items() if k != "failure"}
                    job.error_message = error
                    job.lease_until = 0
                    if kind == "agent" and job.status in {"completed", "failed", "cancelled"}:
                        session.get(AgentTask, job_id).pending_step_id = None
                        step = session.scalar(
                            select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number.desc()).limit(1)
                        )
                        if step and step.status in {"observed", "waiting_user", "executing"}:
                            uncertain = step.status == "executing" and (step.decision or {}).get("decision") in {
                                "CLICK", "TYPE", "SEARCH", "PRESS_KEY", "SET_SLIDER", "SET_CHECKED", "SELECT_OPTION"
                            }
                            step.status = job.status if job.status != "completed" else "failed"
                            step.outcome = {"error": error or "Task stopped before a durable step outcome",
                                            "uncertain_submission": uncertain}
                            if uncertain:
                                job.execution_state = {**job.execution_state, "uncertain_effect": True}
                            if uncertain and not error:
                                from .failures import diagnose
                                job.execution_state = {
                                    **job.execution_state,
                                    "failure": diagnose(session, job, "Task stopped during input; external outcome is uncertain"),
                                }
                    if kind == "agent" and job.status in {"failed", "cancelled"}:
                        from .agent.outcomes import receipt_for
                        task = session.get(AgentTask, job_id)
                        receipt = receipt_for(task, job, task.result, publishable=False)
                        if getattr(runner, "evaluator", None) and not receipt.get("delivery_digest"):
                            task.result = None
                        job.execution_state = {**job.execution_state, "objective_outcome": receipt}
                    if (kind == "agent" and job.status in {"completed", "failed"} and not withheld
                            and isinstance(task.result, dict) and task.result.get("report")):
                        from .agent.report_views import receipt_digest

                        if binding := receipt_digest(job, task):
                            job.execution_state = {**job.execution_state, "report_receipt_digest": binding}
                    if (kind == "agent" and job.status == "completed" and not withheld
                            and getattr(runner, "evaluator", None) and task.options.get("adaptive_experience") == "record"
                            and min(lease_until, limit, runner.deadline) - time.time() > 2):
                        from .cognition.skills.ordering import capture
                        from .cognition.memory.service import best_effort

                        receipt = best_effort(capture, session, job, task)
                        job.execution_state = {**job.execution_state, "comparison_record": receipt}
                    if (kind == "agent" and job.status == "failed" and not withheld
                            and authority.memory_enabled and settings().memory_enabled):
                        from .cognition.memory.experience import record_failed
                        from .cognition.memory.service import best_effort
                        best_effort(record_failed, session, job, session.get(AgentTask, job_id))
                    status = job.status
                    emit(session, job_id, job.status, f"Job {job.status}", error=error)
                    if job.snapshot.get('extraction'):
                        from .extraction.persistence import finish
                        finish(session,job)
                        from .db import ExtractionRun
                        run = session.get(ExtractionRun, job.id)
                        if not error and run and run.status == "partial":
                            from .failures import diagnose
                            job.execution_state = {**job.execution_state, "failure": diagnose(session, job, "Extraction incomplete; inspect dataset issues")}

                    from .automation import event, get_policy
                    if job.status in {"completed","failed","cancelled"} and get_policy(session).notifications:
                        event(session,"job_"+job.status,"warning" if job.status=="failed" else "info",job_id=job.id)
                else:
                    # An interruption can leave a still-owned job without a
                    # publishable status. Revoke it before returning capacity.
                    job.lease_until = 0
                release_lease(session, job_id, token)
                if status:
                    end = min(limit, runner.deadline) if authority and status == "completed" else limit
                    publication.commit_fence(session, lease_until, end if status in {"completed", "queued"} else None,
                                             research=runner if kind == "research" and status == "completed" else None)
                    if status and status != "cancelled" and stop.is_set():
                        # A stop during storage still has one safe rollback
                        # boundary. The job, memory and stream are one write.
                        raise _StopBeforeCommit
        # A completed run is never restarted to honor a late pause.
        # Keep its lease alive and recheck all controls in a fresh transaction.
        while True:
            try:
                paused, stopping = await _settle(asyncio.create_task(database_call(finalize)), stop=stop)
                # An acknowledged publication may already be visible. Never
                # retry it just because the parent was cancelled.
                if not paused:
                    break
                if not stopping:
                    try:
                        await asyncio.sleep(.25)
                        await maintain_lease()
                    except asyncio.CancelledError:
                        stopping = True
                if stopping:
                    status = "cancelled"
            except _StopBeforeCommit:
                # Only record cancellation after a confirmed rollback.
                status, error = "cancelled", None
            except (publication.DeadlineExpired, publication.ProjectionChanged) as exc:
                # SQL rolled back. Report a failure without publishing the
                # proposal, entering learning, or restarting the browser.
                publication_denied = True
                status = "failed"
                error = ("Session duration limit exceeded" if isinstance(exc, publication.DeadlineExpired)
                         else "Publication inputs changed")
            except InterruptedError:
                status = None
                break
        logger.info(json.dumps({"event": "job_finished", "job_id": job_id, "status": status, "error": "job_failed" if error else None}))


async def _shutdown(tasks, config_task, routing, io, redis):
    """Let running jobs finish their cancellation transactions before closing I/O."""
    await asyncio.gather(*tasks, return_exceptions=True)
    if config_task is not None:
        config_task.cancel()
        await asyncio.gather(config_task, return_exceptions=True)
    try:
        await routing.close()
    finally:
        try:
            await io.close()
        finally:
            if redis:
                await redis.aclose()


async def _retire_pickup(pickup, io):
    """Drain a claim that could have committed just before shutdown."""
    if item := await pickup:
        await execute(*item, io=io, retire=True)


async def main():
    loop = asyncio.get_running_loop()
    stop = threading.Event()
    signalled = False

    def notify():
        nonlocal signalled
        if not stop.is_set() and not scheduler.done():
            signalled = True
            stop.set()
            scheduler.cancel()

    def request_stop():
        loop.call_soon_threadsafe(notify)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            signal.signal(sig, lambda *_: request_stop())

    # A signal must interrupt scheduler waits too, including a stalled Redis
    # wakeup, backoff or maintenance SQL. Only the scheduler owns teardown.
    scheduler = asyncio.create_task(_serve(stop))
    try:
        await scheduler
    except asyncio.CancelledError:
        if not signalled or asyncio.current_task().cancelling():
            raise


async def _serve(stop):
    def claim_if_running():
        # Do not take fresh work if a saturated I/O slot opened after a stop.
        if not stop.is_set():
            return claim()

    async def redis_wakeup():
        # Idle SQL polling has its own timer. An empty reply or a completed
        # reconnect backoff must not trigger a second scan moments later.
        while not stop.is_set():
            retry_at = time.monotonic() + 1
            try:
                # A Redis server timeout does not bound a stalled connection.
                async with asyncio.timeout(3):
                    if await redis.blpop("adbot:wakeup", timeout=1):
                        return
            except Exception:
                await asyncio.sleep(1)
            else:
                # Keep even an immediately empty response from spinning.
                remaining = retry_at - time.monotonic()
                if remaining > 0:
                    await asyncio.sleep(remaining)

    routing = manager()
    io = IOExecutor(settings().max_io_threads)
    resources = ResourceMonitor()
    resource_sample = {}
    tasks = set()
    pickup = None
    wakeup = None
    redis = None
    config_task = None
    from .automation import pulse
    from .db import uid
    identifier = uid()
    last_pulse = 0
    try:
        if settings().redis_url:
            from redis.asyncio import Redis
            redis = Redis.from_url(settings().redis_url)
            await redis.ping()
        routing.start()
        from .automation import watch_configuration
        config_task = asyncio.create_task(watch_configuration())
        from .agent.model import warm_local_fallback
        warmup=asyncio.create_task(warm_local_fallback())
        try:
            while not warmup.done() and not stop.is_set():
                await io.run(pulse, identifier, 'worker', {'active_jobs':0,'fallback_ready':False,'phase':'warming_fallback', **io.snapshot()})
                await asyncio.wait([warmup],timeout=10)
            if stop.is_set():
                return
            fallback_ready=warmup.result()
        finally:
            warmup.cancel()
            _, interrupted = await _settle(asyncio.gather(warmup, return_exceptions=True))
            if interrupted:
                raise asyncio.CancelledError
        failures=0
        while not stop.is_set():
            try:
                if time.monotonic()-last_pulse>10:
                    resource_sample = await io.run(resources.sample)
                    await io.run(pulse, identifier, 'worker', {'active_jobs':len(tasks),'last_check':time.time(),'fallback_ready':fallback_ready, **io.snapshot(), **resource_sample, 'resource_backpressure': pressured(resource_sample, settings())})
                    last_pulse=time.monotonic()
                await io.run(recover_expired)
                for task in [t for t in tasks if t.done()]:
                    try:
                        task.result()
                    except (Exception,asyncio.CancelledError):
                        logger.error('worker_task_interrupted')
                tasks = {t for t in tasks if not t.done()}
                from .automation import get_policy
                capacity = (await io.run(get_policy)).concurrency
                while len(tasks) < capacity and not stop.is_set() and not pressured(resource_sample, settings()):
                    # Retain the pending claim, but don't delay cancellation
                    # of live jobs behind a blocked SQL query.
                    pickup = asyncio.create_task(io.run(claim_if_running))
                    item = await asyncio.shield(pickup)
                    pickup = None
                    if item is None:
                        break
                    tasks.add(asyncio.create_task(execute(*item, io=io)))
                # A finished delivery can unblock another queued job even
                # without a new submission. Always return to the normal SQL
                # claim, policy and resource checks before refilling a slot.
                if redis:
                    # Retain a single pending read across local completions.
                    # Cancelling BLPOP on every completion drops connections.
                    if wakeup is None:
                        wakeup = asyncio.create_task(redis_wakeup())
                    await asyncio.wait(tasks | {wakeup}, timeout=1, return_when=asyncio.FIRST_COMPLETED)
                    if wakeup.done():
                        wakeup.result()
                        wakeup = None
                elif tasks:
                    await asyncio.wait(tasks, timeout=.5, return_when=asyncio.FIRST_COMPLETED)
                else:
                    await asyncio.sleep(.5)
                failures=0
            except SQLAlchemyError:
                failures+=1
                logger.error('worker_database_unavailable')
                if failures>=6:
                    raise
                await asyncio.sleep(min(30,2**failures))

    finally:
        stop.set()
        if wakeup is not None:
            tasks.add(wakeup)
        for task in tasks:
            task.cancel()
        if pickup is not None:
            # The normal worker finalizer retains all lease, publication and
            # uncertainty checks. No browser or model dispatch is permitted.
            tasks.add(asyncio.create_task(_retire_pickup(pickup, io)))
        _, interrupted = await _settle(asyncio.create_task(_shutdown(tasks, config_task, routing, io, redis)))
        if interrupted:
            raise asyncio.CancelledError


if __name__ == "__main__":
    asyncio.run(main())
