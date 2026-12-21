"""Exercise cancellation while a real SQL receipt remains with a blocked executor thread."""

import argparse
import asyncio
import hashlib
import io
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


async def check(managed, delayed):
    import probe
    from app.agent import model_accounting

    key = probe.provider_quota.identity("synthetic-receipt", "")
    with probe.transaction() as session:
        session.execute(probe.delete(probe.ProviderQuota))
    worker_entered = asyncio.Event()
    worker_released = asyncio.Event()
    deliver = threading.Event()
    loop = asyncio.get_running_loop()
    reserve = probe.provider_quota.reserve
    calls = []

    def paused(*args):
        receipt = reserve(*args)
        calls.append("committed")
        loop.call_soon_threadsafe(worker_entered.set)
        try:
            assert deliver.wait(20)
            return receipt
        finally:
            loop.call_soon_threadsafe(worker_released.set)

    executor = probe.concurrency.IOExecutor(1) if managed else None
    current = probe.concurrency.active_io.set(executor)
    before_release = False
    stopped = False
    try:
        with patch.object(probe.provider_quota, "reserve", paused):
            task = asyncio.create_task(model_accounting.reserve_shared(key, 19, 0, 0))
            try:
                await asyncio.wait_for(worker_entered.wait(), timeout=10)
                began = time.perf_counter()
                task.cancel()
                if delayed:
                    await asyncio.wait({task}, timeout=6.25)
                    before_release = task.done()
            finally:
                deliver.set()
            try:
                await task
            except asyncio.CancelledError:
                stopped = True
            wait_seconds = time.perf_counter() - began
            await asyncio.wait_for(worker_released.wait(), timeout=5)
    finally:
        probe.concurrency.active_io.reset(current)
        if executor:
            await executor.close()
    with probe.transaction() as session:
        row = session.get(probe.ProviderQuota, key)
        balance = [row.requests, row.tokens]
    checks = {
        "one_admission": calls == ["committed"],
        "cancelled": stopped,
        "stopped_before_receipt_release": not delayed or before_release,
        "quota": balance in ([[0, 0], [1, 19]] if delayed else [[0, 0]]),
    }
    return dict(executor="managed" if managed else "standalone", delayed=delayed,
                calls=len(calls), cancelled=stopped, stopped_while_blocked=before_release if delayed else None,
                cleanup_seconds=getattr(model_accounting, "_CLEANUP_SECONDS", None),
                caller_wait_seconds=round(wait_seconds, 4), quota=balance,
                failed_checks=[key for key, value in checks.items() if not value])


async def worker():
    rows = [await check(managed, delayed) for managed in (False, True) for delayed in (False, True)]
    print(json.dumps(rows))


def run(sha):
    from compare import git

    sha = git("rev-parse", "--verify", sha + "^{commit}").decode().strip()
    with tempfile.TemporaryDirectory() as root:
        archive = git("archive", "--format=tar", sha, "backend/app")
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(root, filter="data")
        result = subprocess.run([sys.executable, "-IB", __file__, "--worker"], cwd=root,
                                timeout=90, capture_output=True, text=True,
                                env={"LANG": "C.UTF-8", "HOME": root, "OPENBLAS_NUM_THREADS": "1",
                                     "OMP_NUM_THREADS": "1"})
    if result.returncode:
        print("worker failed", [line[:120] for line in result.stderr.splitlines()
                                if line.startswith("  File ") or line.startswith("ModuleNotFoundError")][-8:])
        raise RuntimeError("worker failure")
    rows = json.loads(result.stdout)
    assert len(rows) == 4
    passed = sum(not row["failed_checks"] for row in rows)
    print(sha, passed, "of", len(rows))
    for row in rows:
        print(row["executor"], row["delayed"], row["caller_wait_seconds"], row["quota"], row["failed_checks"])
    return dict(revision=sha, app_tree=git("rev-parse", sha + ":backend/app").decode().strip(),
                passed=passed, total=len(rows), samples=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("revision", nargs="*")
    args = parser.parse_args()
    if args.worker:
        asyncio.run(worker())
    else:
        assert args.revision
        result = dict(
            protocol="provider-executor-wait-v1",
            source_sha256={f: hashlib.sha256((HERE.parent / f).read_bytes()).hexdigest()
                           for f in ("probe.py", "compare.py", "cleanup/check.py")},
            results=[run(rev) for rev in args.revision],
        )
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=1)
            stream.write("\n")


if __name__ == "__main__":
    main()
