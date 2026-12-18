"""A cancelled review queued behind unrelated local work should never debit unsent roles."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from threading import Barrier, Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduling import ledger, request, start, synthetic  # noqa: E402


async def trial(slots, cancels):
    from app.agent import claim_review, coordination
    from app.concurrency import IOExecutor, active_io
    from app.config import settings

    settings().agent_parallel_review = True
    inputs = synthetic(f"busy-{slots}-{cancels}")
    ready, release = Barrier(slots + 1), Event()
    queued = asyncio.Event()
    submit = coordination.database_call

    def busy():
        ready.wait(8)
        if not release.wait(8):
            raise TimeoutError("Busy pool not released")

    async def seen(*args, **kwargs):
        queued.set()
        return await submit(*args, **kwargs)

    async with IOExecutor(slots) as pool:
        handle = active_io.set(pool)
        try:
            blockers = [asyncio.create_task(pool.run(busy)) for _ in range(slots)]
            with patch.object(coordination, "database_call", seen):
                try:
                    await asyncio.to_thread(ready.wait, 8)
                    worker = asyncio.create_task(claim_review.review(*request(inputs)))
                    await asyncio.wait_for(queued.wait(), 5)
                    occupied = len(pool.pending)
                    for _ in range(cancels):
                        worker.cancel()
                        await asyncio.sleep(0)
                finally:
                    release.set()
                await asyncio.gather(*blockers)
                result, = await asyncio.wait_for(asyncio.gather(worker, return_exceptions=True), 8)
        finally:
            active_io.reset(handle)
    prior = ledger(inputs)
    feedback = await asyncio.wait_for(claim_review.review(*request(inputs)), 8)
    return {"slots": slots, "cancellations": cancels, "occupied": occupied,
            "cancelled": isinstance(result, asyncio.CancelledError), "pending": len(pool.pending),
            "correct_control": result == ["disputed_operand for claim 1"] if not cancels else None,
            "prior_active": bool((prior.get("review_ledger") or {}).get("active")),
            "charged_before_retry": prior.get("review_units", 0), "charged_after_retry": ledger(inputs)["review_units"],
            "retry_correct": feedback == ["disputed_operand for claim 1"]}


async def main():
    rows = [await trial(slots, cancel) for slots in (1, 2, 4) for cancel in (0, 1, 3)]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-waiting-") as root:
        engine = start(root)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
