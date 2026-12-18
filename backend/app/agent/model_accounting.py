"""One-way settlement of a single admitted generation attempt.

The task and shared SQL ledgers already hold the full reservation. Once a
settlement begins it must never be repeated, even across cancellation or an
unknown ledger outcome. Rejected dispatches count against RPM, unissued ones
can be released, and ambiguous generations retain both estimates.
"""
import asyncio
from dataclasses import dataclass
from inspect import getattr_static
import logging
import time
from types import MethodType
from typing import Callable

from ..concurrency import finish_after_cancellation


_LOCAL_LEDGER = object()
# Only applies after a stop, per local operation. A stalled lock or SQL
# receipt cannot claim the worker's entire remaining lease for cleanup.
_CLEANUP_SECONDS = 5.0
# A standalone IOExecutor must finish draining its native thread even
# after the caller's receipt deadline. Retain that exact task until done.
_draining: set[asyncio.Task] = set()


def local_ledger(callback):
    """Opt an internal SQL-only callback into cancellation reconciliation."""
    callback._local_ledger = _LOCAL_LEDGER
    return callback


def is_local_ledger(callback):
    # Do not execute a custom callback's attribute hooks during admission.
    if isinstance(callback, MethodType):
        callback = callback.__func__
    return getattr_static(callback, "_local_ledger", None) is _LOCAL_LEDGER


class HintsRevoked(RuntimeError):
    """No task charge was made. Retry admission without optional history."""


class AdmissionScopeChanged(InterruptedError):
    """The scope of a new dispatch changed before any task charge."""


class AdmissionPaused(RuntimeError):
    """Reacquire both admissions after the worker acknowledges resumption."""

    def __init__(self, gate):
        super().__init__("Model admission paused")
        self.gate = gate

    async def wait(self):
        if self.gate is None or self.gate.is_set():
            # A committed pause can precede the worker's next control poll.
            await asyncio.sleep(0.25)
        if self.gate is not None:
            await self.gate.wait()


def check_model_admission(session, job, gate):
    """Mirror the worker's durable controls under the job's write lease.

    Only call on new admissions. Already issued work must be reconciled
    even when the next dispatch has been canceled or paused.
    """
    from ..automation import get_policy
    from ..jobs import admission_deadline

    control = get_policy(session)
    if (job.cancel_requested or control.emergency_stop or job.job_type in control.disabled
            or job.website_id in control.disabled_websites):
        raise asyncio.CancelledError
    if (job.pause_requested or control.paused or job.status == "paused"
            or gate is not None and not gate.is_set()):
        raise AdmissionPaused(gate)
    return admission_deadline(session, job)


def _drained(pending):
    _draining.discard(pending)
    if not pending.cancelled():
        pending.exception()


async def _finish(pending):
    # Wait for a receipt through repeated stops, with one fixed deadline.
    # Cancelling a database_call can itself wait for its standalone pool
    # to close. Keep ownership of that drain without blocking cancellation
    # or interpreting a late result as permission to refund or retry.
    if not pending.done():
        wait = asyncio.create_task(asyncio.wait((pending,), timeout=_CLEANUP_SECONDS))
        await finish_after_cancellation(wait)
    if not pending.done():
        _draining.add(pending)
        pending.add_done_callback(_drained)
        pending.cancel()
        raise asyncio.CancelledError
    return pending.result()


async def _reconcile(operation):
    try:
        await _finish(asyncio.create_task(operation))
    except (Exception, asyncio.CancelledError):
        # The caller is already stopping. Never replay an uncertain write.
        logging.getLogger(__name__).error("Interrupted provider ledger reconciliation")


async def _owned(operation, reconcile=None):
    """Hand off one local result or reconcile it before propagating a stop."""
    pending = asyncio.create_task(operation)
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        try:
            receipt = await _finish(pending)
        except (Exception, asyncio.CancelledError):
            # A rejected or unknown reservation has no refundable receipt.
            pass
        else:
            if reconcile is not None:
                await _reconcile(reconcile(receipt))
        raise


async def reserve_shared(key, tokens, rpm, tpm):
    from ..concurrency import database_call
    from ..provider_quota import reserve, release

    return await _owned(database_call(reserve, key, tokens, rpm, tpm),
                        lambda receipt: database_call(release, key, receipt))


async def reserve_task(charge, prompt, completion, metadata, quota_update, key, receipt, *, local):
    from ..provider_quota import release

    # A task admission has no wire effects. Confirmed task receipts can
    # release tokens, even when cancellation arrived during the SQL commit.
    try:
        admission = charge(prompt, completion, 0, True, metadata)
        if local:
            return await _owned(admission, lambda result: charge(0, 0, 0, False, result))
        return await admission
    except asyncio.CancelledError:
        await _reconcile(quota_update(release, key, receipt))
        raise
    except Exception:
        await _owned(quota_update(release, key, receipt))
        raise


@dataclass(slots=True)
class Admission:
    task_charge: Callable
    quota_update: Callable
    reservation: object
    quota_key: str
    quota_receipt: tuple
    prompt: int
    completion: int
    totals: dict
    started: float
    settled: bool = False
    local: bool = False

    async def _settle(self, prompt, completion, *, unissued=False):
        if self.settled:
            return
        self.settled = True
        # Only finite internal ledgers may join the two writes through a
        # stop. Third-party callbacks remain immediately cancelable.
        write = self._commit(prompt, completion, unissued)
        if self.local:
            await _owned(write)
        else:
            await write

    async def _commit(self, prompt, completion, unissued):
        from ..provider_quota import release, settle

        if unissued or prompt + completion != self.quota_receipt[1]:
            args = () if unissued else (prompt + completion,)
            update = self.quota_update(release if unissued else settle, self.quota_key, self.quota_receipt, *args)
            if self.local:
                await update
            else:
                # A stop during shared SQL can still yield a confirmed
                # receipt. Offer it to the caller once, without waiting on
                # arbitrary external work after cancellation.
                await _owned(update, lambda _: self._stopped_charge(prompt, completion))
        await self._charge(prompt, completion)

    async def _stopped_charge(self, prompt, completion):
        async with asyncio.timeout(0):
            await self._charge(prompt, completion)

    async def _charge(self, prompt, completion):
        await self.task_charge(prompt, completion, (time.monotonic() - self.started) * 1000,
                               False, self.reservation)

    async def reject(self, *, unissued=False):
        await self._settle(0, 0, unissued=unissued)

    async def retain(self, *, stopping=False):
        if self.settled:
            return
        self.totals["estimated_input"] += self.prompt
        self.totals["estimated_output"] += self.completion
        if stopping:
            # A stop on the wire precedes settlement. Both ledgers already
            # hold the estimate. Give only bounded time to finalize it,
            # without requiring another cancellation to interrupt the wait.
            self.settled = True
            charge = self._charge if self.local else self._stopped_charge
            await _reconcile(charge(self.prompt, self.completion))
            return
        await self._settle(self.prompt, self.completion)

    async def record(self, prompt, completion):
        await self._settle(prompt, completion)
