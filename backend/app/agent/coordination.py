"""Job-fenced, read-only delegation at the existing verifier boundary.

The parent owns all SQL operations and tools. Only validated, indexed findings
cross the checkpoint boundary. Changing review algorithms requires a new version.
"""
import asyncio
from dataclasses import dataclass, field
import math
import threading
import time

from sqlalchemy import bindparam, select

from ..automation import policy_for_control
from ..concurrency import database_call, finish_after_cancellation
from ..db import AgentTask, AutomationControl, transaction, uid
from ..jobs import claim_deadline, owned_job
from .publication import commit_fence
from .review_protocol import digest


VERSION = 12
# Read the current task and controls together, only after the ownership
# lock has been acquired. Never cache the returned values between admissions.
_ADMISSION = (
    select(AgentTask.objective, AgentTask.mode, AgentTask.options, AgentTask.pending_step_id,
           AgentTask.memory["adaptive_budget"].label("budget"), AutomationControl)
    .select_from(AgentTask)
    .outerjoin(AutomationControl, AutomationControl.id == 1)
    .where(AgentTask.job_id == bindparam("review_job"))
)


@dataclass(frozen=True, slots=True)
class Parent:
    job_id: str
    token: str = field(repr=False)
    owner: str = field(repr=False)
    website: str
    contract: str
    work: str
    deadline: float
    roles: tuple[str, ...]
    ticket: str = field(default_factory=uid)

    @classmethod
    def bind(cls, runner, review, inputs):
        contract = digest([runner.objective, runner.mode, runner.snapshot["allowed_domains"]])
        work = digest([VERSION, runner.id, runner.memory_owner, runner.memory_namespace, contract, inputs])
        return cls(runner.id, runner.token, runner.memory_owner, runner.memory_namespace,
                   contract, work, runner.deadline, review.roles)

    def revalidate(self, runner):
        if (runner.id != self.job_id or runner.token != self.token or runner.memory_owner != self.owner
                or runner.memory_namespace != self.website
                or self.contract != digest([runner.objective, runner.mode, runner.snapshot["allowed_domains"]])):
            raise ValueError("Review scope changed during verification")


def _capacity(session, job_id, token, parent=None, *, release=False, inline=False):
    if inline and session.get_bind().dialect.name == "sqlite":
        # Inline review reads the complete claim and current policy twice,
        # never changing either. Legacy sqlite3 starts no transaction for
        # SELECT alone. Pin one snapshot without taking the sole writer lock.
        connection = session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")
    job = owned_job(session, job_id, token, write=not inline)
    # A live worker owns a bundle of execution, browser, domain and network
    # resources. Any one can expire before the next heartbeat. The standalone
    # review API has only a parent lease until a worker has actually started.
    lease_until = job.lease_until
    if job.execution_state.get("worker_started"):
        lease_until = claim_deadline(session, job, token)
        if lease_until is None:
            raise InterruptedError("Independent review lost its worker assignment")
    # Keep large evidence collections, session state and memory outside admission.
    task = session.execute(_ADMISSION, {"review_job": job.id}).one_or_none()
    if not task or job.job_type != "agent" or (parent and (
            job.owner != parent.owner or job.website_id != parent.website
            or digest([task.objective, task.mode, job.snapshot["allowed_domains"]]) != parent.contract)):
        raise ValueError("Review scope changed")
    policy = policy_for_control(task.AutomationControl)
    if not release and (job.cancel_requested or policy.emergency_stop or job.job_type in policy.disabled
            or job.website_id in policy.disabled_websites):
        raise asyncio.CancelledError
    budget = task.budget or {}
    deadline = budget.get("deadline")
    limits = (budget.get("max_steps"), task.options.get("max_steps"))
    used = job.execution_state.get("review_units", 0)
    if (type(deadline) not in (float, int) or not math.isfinite(deadline)
            or any(type(v) is not int or v <= 0 for v in limits) or type(used) is not int or used < 0):
        raise ValueError("Invalid review budget")
    now = time.time()
    if lease_until <= now:
        raise InterruptedError("Independent review lease expired")
    if parent:
        deadline = min(deadline, parent.deadline)
    if not release and deadline <= now:
        raise TimeoutError("Independent review deadline exhausted")
    if not release and (policy.paused or job.status == "paused" or job.pause_requested or task.pending_step_id is not None):
        return None
    if not release and job.status not in {"running", "waiting_user"}:
        raise ValueError("Review requires an active task")
    return job, used, 2 * min(20, *limits), lease_until, None if release else deadline


def _charge(job, used, maximum, count):
    if used + count > maximum:
        raise ValueError("Independent review budget exhausted")
    job.execution_state = {**job.execution_state, "review_units": used + count}
    return used + count


def _ledger(job, used):
    if "review_ledger" not in job.execution_state:
        return {}, None
    saved = job.execution_state["review_ledger"]
    if not isinstance(saved, dict) or type(saved.get("version")) is not int:
        raise ValueError("Invalid specialist checkpoint")
    if saved["version"] != VERSION:
        # Old results cannot be reused. The durable debit remains in force.
        return {}, None
    done, active, spent = saved.get("done"), saved.get("active"), saved.get("spent")
    if (not isinstance(done, dict) or type(spent) is not int or not 0 <= spent <= used
            or len(done) > spent or sum(map(len, done.values())) > spent):
        raise ValueError("Invalid specialist accounting")
    if saved.get("seal") != digest([VERSION, job.id, job.owner, active, done, spent]):
        raise ValueError("Invalid specialist checkpoint")
    return dict(done), active


def reserve(job_id, token):
    """Original two-unit admission API. Every path shares the same durable ceiling."""
    with transaction() as session:
        capacity = _capacity(session, job_id, token)
        if capacity:
            job, used, maximum, lease_until, deadline = capacity
            _ledger(job, used)
            used = _charge(job, used, maximum, 2)
            commit_fence(session, lease_until, deadline)
            return used, maximum


def _transition(parent, operation, role=None, message=None):
    """The existing worker lease is the sole authority to admit, checkpoint or reconcile."""
    with transaction() as session:
        capacity = _capacity(session, parent.job_id, parent.token, parent,
                             release=operation == "interrupt", inline=operation == "inline")
        if not capacity:
            return None
        job, used, maximum, lease_until, deadline = capacity
        if operation == "inline":
            return used, maximum
        # Bind work to the submitted contract and the explicitly installed
        # verification policy. Never use an old result with fresh rights.
        key = digest([parent.work, job.payload_hash, parent.roles])
        done, active = _ledger(job, used)
        reports = dict(done.get(key, {}))
        if not set(reports) <= set(parent.roles) or used > maximum:
            raise ValueError("Invalid specialist accounting")
        ticket = [job.retry_count, parent.ticket, key]
        if operation == "start":
            # A new parent lease may recover the interrupted, pure children.
            # Previously reserved work stays charged even if no reply arrived.
            if active and active[0] == job.retry_count:
                raise ValueError("An independent review is already active")
            if set(reports) == set(parent.roles):
                if not active:
                    return used, maximum, reports
                # The old worker may have disappeared after storing the last
                # child reply but before closing the parent ticket.
                active = None
            else:
                used = _charge(job, used, maximum, len(parent.roles) - len(reports))
                active = ticket
        elif active != ticket:
            raise InterruptedError("Independent review ownership changed")
        elif operation == "store":
            if role not in parent.roles or role in reports:
                raise ValueError("Unassigned or repeated specialist")
            reports[role] = message
            done[key] = reports
        elif operation == "finish":
            if set(reports) != set(parent.roles):
                raise ValueError("Independent review dependencies are incomplete")
            active = None
        elif operation == "interrupt":
            active = None
        else:
            raise ValueError("Unknown review operation")
        record = {"version": VERSION, "active": active, "done": done, "spent": used,
                  "seal": digest([VERSION, job.id, job.owner, active, done, used])}
        job.execution_state = {**job.execution_state, "review_ledger": record}
        commit_fence(session, lease_until, deadline)
        return used, maximum, reports


async def _owned_call(function, *args, stop=None):
    """Do not retire a ticket while its debit, child or release can still run."""
    pending = asyncio.create_task(database_call(function, *args))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        if stop is not None:
            stop.set()
        # IOExecutor retains the thread's slot if its waiter is cancelled.
        # Join the original operation instead, including when it faults.
        await finish_after_cancellation(asyncio.gather(pending, return_exceptions=True))
        raise


async def _ready(gate, parent, operation, *args):
    withdrawn = threading.Event() if operation == "start" else None

    def admit():
        # The executor may still be waiting for a slot when the parent
        # stops. Once this dispatch point is crossed, always keep the debit.
        if not withdrawn.is_set():
            return _transition(parent, "start")

    while True:
        await gate.wait()
        if withdrawn is not None:
            transition = await _owned_call(admit, stop=withdrawn)
        else:
            transition = await _owned_call(_transition, parent, operation, *args)
        if transition:
            return transition
        await asyncio.sleep(.25)


async def _run_all(stopped, operations):
    tasks = [asyncio.create_task(op) for op in operations]
    joined = asyncio.gather(*tasks)
    try:
        # Signal running CPU loops before waiting for their executor slots to
        # drain. A cancellation of gather itself waits for children first.
        return await asyncio.shield(joined)
    except BaseException:
        stopped.set()
        for task in tasks:
            task.cancel()
        await finish_after_cancellation(asyncio.gather(joined, *tasks, return_exceptions=True))
        raise


async def dispatch(runner, review, binding, calls, *, parallel):
    """Run the parent's fixed assignment graph. No generated task, tool, policy or code is accepted."""
    if tuple(calls) != review.roles:
        raise ValueError("Unexpected specialist assignment")
    parent = Parent.bind(runner, review, binding) if hasattr(runner, "token") else None
    stopped = threading.Event()
    deadline = parent.deadline if parent else None

    def checkpoint():
        if stopped.is_set():
            raise InterruptedError("Independent review interrupted")
        if deadline is not None and time.time() >= deadline:
            raise TimeoutError("Independent review deadline exhausted")

    def check(role):
        checkpoint()
        return review.encode(role, calls[role](checkpoint))

    if not parent:
        return {role: check(role) for role in calls}, {}
    async with asyncio.timeout(max(0, parent.deadline - time.time())):
        if not parallel:
            # Keep both safety checks. Large inline reviews run serially on
            # one bounded thread so control and heartbeat polling stay live.
            def serial():
                return {role: check(role) for role in calls}
            await _ready(runner.gate, parent, "inline")
            if sum(len(text) for _, text in review.observations) > 4096:
                reports, = await _run_all(stopped, [_owned_call(serial)])
            else:
                reports = serial()
            await _ready(runner.gate, parent, "inline")
            parent.revalidate(runner)
            return reports, {}

        async def run(role):
            await runner.gate.wait()
            packed = await _owned_call(check, role)
            await _ready(runner.gate, parent, "store", role, packed)

        try:
            used, maximum, completed = await _ready(runner.gate, parent, "start")
            if len(completed) < len(calls):
                await _run_all(stopped, [run(role) for role in calls if role not in completed])
                used, maximum, reports = await _ready(runner.gate, parent, "finish")
            else:
                reports = completed
            parent.revalidate(runner)
            return reports, {"used": used, "maximum": maximum, "reused": [r for r in calls if r in completed]}
        except BaseException:
            try:
                await _owned_call(_transition, parent, "interrupt")
            except (InterruptedError, TimeoutError, ValueError, asyncio.CancelledError):
                # A revoked worker cannot clear another attempt's reservation.
                pass
            raise
