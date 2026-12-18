"""Caller lifetime must cover an already running SQL interrupt, even under repeated cancellation."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduling import ledger, request, start, synthetic  # noqa: E402


async def probe(slots, when, repeated):
    from app.agent import claim_review, coordination
    from app.concurrency import IOExecutor, active_io
    from app.config import settings

    settings().agent_parallel_review = True
    inputs = synthetic(f"active-interrupt-{slots}-{when}-{repeated}")
    admitted, release, cleaning, resume = Event(), Event(), Event(), Event()
    transition = coordination._transition

    def wait(entered, allow):
        entered.set()
        if not allow.wait(10):
            raise TimeoutError("Barrier timeout")

    def delayed(parent, op, *args):
        if op == "interrupt" and when == "before":
            wait(cleaning, resume)
        result = transition(parent, op, *args)
        if op == "start":
            wait(admitted, release)
        if op == "interrupt" and when == "after":
            wait(cleaning, resume)
        return result

    async with IOExecutor(slots) as pool:
        handle = active_io.set(pool)
        try:
            with patch.object(coordination, "_transition", delayed):
                task = asyncio.create_task(claim_review.review(*request(inputs)))
                try:
                    if not await asyncio.to_thread(admitted.wait, 5):
                        raise TimeoutError("No reservation")
                    task.cancel()
                    await asyncio.sleep(0)
                    release.set()
                    if not await asyncio.to_thread(cleaning.wait, 5):
                        raise TimeoutError("No cleanup")
                    for _ in range(repeated):
                        task.cancel()
                        await asyncio.sleep(0)
                    done, _ = await asyncio.wait({task}, timeout=.05)
                    early = bool(done)
                    visible = early and bool(ledger(inputs)["review_ledger"]["active"])
                finally:
                    release.set()
                    resume.set()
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
    return {"slots": slots, "blocked": when, "extra": repeated, "returned_early": early,
            "active_at_early_return": visible, "cancelled": cancelled, "pending": len(pool.pending),
            "active": active, "retry_correct": recovered, "charged_before_retry": state.get("review_units"),
            "charged_after_retry": ledger(inputs).get("review_units")}


async def main():
    rows = [await probe(slots, when, repeated) for slots in (1, 4)
            for when in ("before", "after") for repeated in (0, 1, 5)]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-joining-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
