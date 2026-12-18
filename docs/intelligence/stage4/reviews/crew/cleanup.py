"""Repeat cancellation while interruption cleanup is waiting for a bounded I/O slot."""
import asyncio
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile
from threading import Event, Lock
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduling import ledger, request, start, synthetic  # noqa: E402


async def probe(slots, repeats):
    from app.agent import claim_review, coordination
    from app.concurrency import IOExecutor, active_io
    from app.config import settings

    settings().agent_parallel_review = True
    inputs = synthetic(f"queued-cleanup-{slots}-{repeats}")
    full, release, cleanup = Event(), Event(), Event()
    lock = Lock()
    workers = set()
    original_call = coordination.database_call

    def delayed(function):
        def run(*args):
            with lock:
                workers.add(function.__name__)
                if len(workers) == slots:
                    full.set()
            if not release.wait(10):
                raise TimeoutError("Child barrier timeout")
            return function(*args)
        return run

    async def observed(function, *args, **kwargs):
        if function is coordination._transition and args[1] == "interrupt":
            cleanup.set()
        return await original_call(function, *args, **kwargs)

    async with IOExecutor(slots) as pool:
        handle = active_io.set(pool)
        try:
            with ExitStack() as guard:
                guard.enter_context(patch.object(coordination, "database_call", observed))
                for name in ("analyze", "challenge", "reconcile_operands", "investigate"):
                    guard.enter_context(patch.object(claim_review, name, delayed(getattr(claim_review, name))))
                task = asyncio.create_task(claim_review.review(*request(inputs)))
                try:
                    if not await asyncio.to_thread(full.wait, 5):
                        raise TimeoutError("Worker slots never filled")
                    task.cancel()
                    queued = await asyncio.to_thread(cleanup.wait, .5)
                    for _ in range(repeats - 1):
                        task.cancel()
                        await asyncio.sleep(0)
                finally:
                    release.set()
                cancelled = False
                try:
                    await asyncio.wait_for(task, 5)
                except asyncio.CancelledError:
                    cancelled = True
        finally:
            active_io.reset(handle)
    state = ledger(inputs)
    active = bool(state.get("review_ledger", {}).get("active"))
    try:
        feedback = await asyncio.wait_for(claim_review.review(*request(inputs)), 5)
        recovered = feedback == ["disputed_operand for claim 1"]
    except (ValueError, InterruptedError):
        recovered = False
    return {"slots": slots, "cancellations": repeats, "queued": queued, "cancelled": cancelled,
            "pending": len(pool.pending), "active": active, "retry_correct": recovered,
            "charged_before_retry": state.get("review_units"), "charged_after_retry": ledger(inputs).get("review_units")}


async def main():
    rows = [await probe(slots, repeats) for slots in (1, 2, 4) for repeats in (1, 2, 4)]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-cleanup-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
