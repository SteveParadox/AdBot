"""Controlled four-way worker comparison, ordinary routing, deterministic specialist checks only."""
import asyncio
import json
from pathlib import Path
import random
import resource
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scheduling import prepare, request, start  # noqa: E402
from benchmark_stage4_coordination import state  # noqa: E402

CASES = {
    "aligned": ("Pecan costs 20% more than Cypress.", "Pecan costs €66.00."),
    "calculation": ("Pecan costs 25% more than Cypress.", "Pecan costs €66.00."),
    "counterprice": ("Pecan costs 20% more than Cypress.", "Pecan costs €72."),
    "unrelated": ("Pecan costs 20% more than Cypress.", "Tarragon costs €72."),
}
SEED = 2791


def assemble(label, count):
    from app.agent.contracts import Claim

    proposal, counter = CASES[label]
    passages = ("Pecan costs €66.", "Cypress costs €55.", "Orchid costs €18.", counter) + tuple(
        f"Shipment {i} includes a printed warranty and a list of the regional service contacts. "
        "Dispatch times depend on the selected delivery zone."
        for i in range(count - 4))
    runner, _, evidence = prepare((label, None, (), passages))
    claims = [Claim(text=proposal, evidence_ids=["1", "2"]), Claim(text="Orchid is priced at €18.", evidence_ids=["3"])]
    return request((runner, claims, evidence))


async def measure(name, submission):
    from app.agent.claim_review import review

    begin = time.perf_counter_ns()
    findings = await review(*submission)
    elapsed = (time.perf_counter_ns() - begin) / 1e6
    record = submission[0].memory["claim_review"]
    return {"case": name, "elapsed_ms": round(elapsed, 4), "mode": record["mode"],
            "accepted": not findings, "feedback": findings, "roles": record["roles"]}


async def batch(trial, count, parallel, pool):
    from app.config import settings

    settings().agent_parallel_review = parallel
    requests = {key: assemble(key, count) for key in CASES}
    cpu = time.process_time_ns()
    start_time = time.perf_counter_ns()
    before = pool.operations
    rows = await asyncio.gather(*(measure(key, value) for key, value in requests.items()))
    elapsed = (time.perf_counter_ns() - start_time) / 1e6
    cpu = (time.process_time_ns() - cpu) / 1e6
    for row in rows:
        row.update(state(requests[row["case"]][0].id))
    return {"trial": trial, "observations": count, "parallel": parallel, "elapsed_ms": round(elapsed, 4),
            "cpu_ms": round(cpu, 4), "io_operations": pool.operations - before, "attempts": rows}


async def main():
    from app.concurrency import IOExecutor, active_io

    rng = random.Random(SEED)
    rows = []
    async with IOExecutor(4) as pool:
        handle = active_io.set(pool)
        try:
            # Both routes run once before measurement to amortize cold imports and SQL compilation.
            for mode in (False, True):
                await batch(0, 4, mode, pool)
            for trial in range(1, 4):
                for count in rng.sample((4, 64), 2):
                    for mode in rng.sample((False, True), 2):
                        rows.append(await batch(trial, count, mode, pool))
        finally:
            active_io.reset(handle)
    print(json.dumps({"seed": SEED, "slots": pool.workers, "io_drained": not pool.pending,
                      "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "batches": rows}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-capacity-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
