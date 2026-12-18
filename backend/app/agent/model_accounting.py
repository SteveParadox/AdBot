"""One-way settlement of a single admitted generation attempt.

The task and shared SQL ledgers already hold the full reservation. Once a
settlement begins it must never be repeated, even across cancellation or an
unknown ledger outcome. Rejected dispatches count against RPM, unissued ones
can be released, and ambiguous generations retain both estimates.
"""
import asyncio
from dataclasses import dataclass
import logging
import time
from typing import Callable

from ..concurrency import finish_after_cancellation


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


async def reserve_shared(key, tokens, rpm, tpm):
    from ..concurrency import database_call
    from ..provider_quota import reserve, release

    # Cancellation cannot roll back a transaction already running in the
    # executor. Keep ownership of the result until it can be handed off or
    # refunded. No task admission or provider dispatch has happened yet.
    pending = asyncio.create_task(database_call(reserve, key, tokens, rpm, tpm))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        try:
            receipt = await finish_after_cancellation(pending)
        except Exception:
            # A rejected or unknown reservation has no refundable receipt.
            pass
        else:
            try:
                refund = asyncio.create_task(database_call(release, key, receipt))
                await finish_after_cancellation(refund)
            except Exception:
                # Preserve cancellation. Never replay an uncertain refund.
                logging.getLogger(__name__).error("Interrupted shared provider quota refund")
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

    async def _settle(self, prompt, completion, *, unissued=False):
        from ..provider_quota import release, settle

        if self.settled:
            return
        self.settled = True
        if unissued:
            await self.quota_update(release, self.quota_key, self.quota_receipt)
        elif prompt + completion != self.quota_receipt[1]:
            await self.quota_update(settle, self.quota_key, self.quota_receipt, prompt + completion)
        await self.task_charge(prompt, completion, (time.monotonic() - self.started) * 1000,
                               False, self.reservation)

    async def reject(self, *, unissued=False):
        await self._settle(0, 0, unissued=unissued)

    async def retain(self):
        if self.settled:
            return
        self.totals["estimated_input"] += self.prompt
        self.totals["estimated_output"] += self.completion
        await self._settle(self.prompt, self.completion)

    async def record(self, prompt, completion):
        await self._settle(prompt, completion)
