"""Exercise nested cancellation while the specialist admission has an outstanding SQL operation."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduling import ledger, request, start, synthetic  # noqa: E402


async def probe(slots, stage, repeats):
    from app.agent import claim_review, coordination
    from app.concurrency import IOExecutor, active_io
    from app.config import settings

    settings().agent_parallel_review = True
    inputs = synthetic("cancel-" + str(slots) + "-" + stage + "-" + str(repeats))
    entered, release, cleanup = Event(), Event(), Event()
    transition = coordination._transition

    def barrier():
        entered.set()
        if not release.wait(10):
            raise TimeoutError("Barrier timeout")

    def delayed(parent, op, *args):
        if op == "start" and stage == "before":
            barrier()
        try:
            result = transition(parent, op, *args)
            if op == "start" and stage == "after":
                barrier()
            return result
        finally:
            if op == "interrupt":
                cleanup.set()

    async with IOExecutor(slots) as pool:
        handle = active_io.set(pool)
        try:
            with patch.object(coordination, "_transition", delayed):
                task = asyncio.create_task(claim_review.review(*request(inputs)))
                try:
                    if not await asyncio.to_thread(entered.wait, 5):
                        raise TimeoutError("No admission")
                    for _ in range(repeats):
                        task.cancel()
                        await asyncio.sleep(0)
                    # Give any cleanup queued on a second slot time to run first.
                    early_cleanup = await asyncio.to_thread(cleanup.wait, .1)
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
    return {"slots": slots, "blocked": stage, "cancellations": repeats, "early_cleanup": early_cleanup,
            "cancelled": cancelled, "pending": len(pool.pending), "active": active, "retry_correct": recovered,
            "charged_before_retry": state.get("review_units"), "charged_after_retry": ledger(inputs).get("review_units")}


async def main():
    rows = [await probe(slots, stage, repeats) for slots in (1, 2)
            for stage in ("before", "after") for repeats in (1, 2)]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-interruptions-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
