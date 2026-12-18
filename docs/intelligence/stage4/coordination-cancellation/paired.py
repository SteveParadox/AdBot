"""Alternate two revisions at each four-case batch using the same public reviewer workload."""
import asyncio
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import resource
import subprocess
import sys
import tempfile

REVISIONS = (
    "3451f89c4f85147a978b5f7d11fa1cff10f6e59e",
    "e15499f16d59208ef7fd791c093feda8ca2e7c05",
)
BLOCKS = 8


async def measure():
    from capacity import SEED, batch
    from app.concurrency import IOExecutor, active_io

    async with IOExecutor(4) as pool:
        token = active_io.set(pool)
        try:
            for mode in (False, True):
                await batch(0, 4, mode, pool)
            print("ready", flush=True)
            for _ in range(BLOCKS):
                rng = random.Random(SEED)
                for trial in range(1, 4):
                    for count in rng.sample((4, 64), 2):
                        for paired in rng.sample((False, True), 2):
                            if sys.stdin.readline() != "go\n":
                                return
                            row = await batch(trial, count, paired, pool)
                            if pool.pending:
                                raise RuntimeError("I/O still active")
                            print(json.dumps(row, separators=(",", ":")), flush=True)
            print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
        finally:
            active_io.reset(token)


def compare(crew, output):
    from rerun import export
    from audit import throughput

    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        workers = {}
        for revision in REVISIONS:
            root = Path(folder) / revision
            export(revision, root)
            workers[revision] = stack.enter_context(subprocess.Popen(
                [sys.executable, "-IB", Path(__file__).resolve(), crew, "--worker"],
                cwd=root, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            ))
        if any(child.stdout.readline().strip() != "ready" for child in workers.values()):
            raise RuntimeError("Incomplete warmup")
        rows = []
        for block in range(1, BLOCKS + 1):
            results = {rev: [] for rev in REVISIONS}
            for index in range(12):
                # Both orders for every position over consecutive blocks.
                order = REVISIONS if (index + block) % 2 else REVISIONS[::-1]
                for revision in order:
                    child = workers[revision]
                    print("go", file=child.stdin, flush=True)
                    row = json.loads(child.stdout.readline())
                    results[revision].append(row)
                    rows.append(dict(revision=revision, block=block, batch=row))
            for batches in results.values():
                throughput(dict(seed=2791, slots=4, io_drained=True, rss_kib=None, batches=batches))
        for revision, child in workers.items():
            rows.append(dict(revision=revision, peak_rss_kib=int(child.stdout.readline())))
            if child.wait(timeout=30):
                raise RuntimeError("Probe failed")
    with output.open("x") as stream:
        for row in rows:
            print(json.dumps(row, separators=(",", ":")), file=stream)


if __name__ == "__main__":
    for name in tuple(os.environ):
        if name.startswith("ADBOT_"):
            os.environ.pop(name)
    path = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(path))
    if sys.argv[2] == "--worker":
        from capacity import start

        with tempfile.TemporaryDirectory() as directory:
            engine = start(directory)
            try:
                asyncio.run(measure())
            finally:
                engine.dispose()
    else:
        compare(path, Path(sys.argv[2]))
