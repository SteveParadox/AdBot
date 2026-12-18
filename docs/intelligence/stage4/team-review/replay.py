"""Forced worker interruption after review. See REPLAY.md. No labels are read."""
import argparse
import asyncio
from contextlib import chdir
import io
from itertools import product
import json
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SEED = 76145


def notes(count):
    return [
        f"Catalog entry {n}. Part {n} weighs {n + 10} grams. The service period is {n + 8} months. "
        "Separate packing and assembly instructions appear in the technical bulletin. "
        "Unless otherwise noted the manufacturer includes a printed warranty and an installation guide."
        for n in range(1, count + 1)
    ]


async def verify(probe, runner, claims, evidence):
    from benchmark_stage4_coordination import check, state

    result = {}
    with probe.timing(result):
        issues = await check((runner, claims, evidence))
    result.update(accepted=not issues, reused=runner.memory["claim_review"].get("reused", []),
                  **probe.snapshot(runner), **state(runner.id))
    return result


async def episode(probe, cases, key, extra, count, parallel):
    from app.agent.contracts import Claim
    from app.agent.runner import AgentRunner
    from app.config import settings
    from app.db import Job, transaction
    from app.jobs import claim, recover_expired, release_lease
    from benchmark_stage4_coordination import prepare

    case = cases[key]
    observations = case["observations"] + notes(count - 3)
    settings().agent_parallel_review = parallel
    worker, _, evidence = prepare(("comparative", None, (), observations))

    def proposal():
        return [Claim(text=case["claim"], evidence_ids=["1", "2"])]

    await worker.checkpoint(SimpleNamespace(tabs={}, active="main"))
    first = await verify(probe, worker, proposal(), evidence)
    # Crash after review, before persisting the result. Only child work
    # committed by the coordinator can survive independently of task memory.
    with transaction() as session:
        session.get(Job, worker.id).lease_until = 0
    recovery = {}
    with probe.timing(recovery):
        recover_expired()
        resumed = AgentRunner(*claim())
        resumed.research_mode = True
        if (resumed.id != worker.id or resumed.token == worker.token
                or resumed.memory["evidence"] != list(evidence.values()) or "claim_review" in resumed.memory):
            raise ValueError("Recovery did not restore the original review boundary")
        restored = {row["id"]: row for row in resumed.memory["evidence"]}
        if extra:
            if cases[extra]["claim"] != case["claim"]:
                raise ValueError("Changed proposal")
            ref = str(count + 1)
            restored[ref] = {"id": ref, "step_id": count + 1, "quote": cases[extra]["observations"][2],
                             "url": f"https://example.invalid/{ref}"}
            resumed.memory["evidence"].append(restored[ref])
    retry = await verify(probe, resumed, proposal(), restored)
    with transaction() as session:
        release_lease(session, resumed.id, resumed.token)
        session.get(Job, resumed.id).status = "cancelled"  # Isolated fixture cleanup, never publish.
    return {"first": first, "recovery": recovery, "retry": retry, "key": key, "extra": extra,
            "observations": count, "parallel": parallel,
            "source_bytes": sum(len(text.encode()) for text in observations)}


async def measure(probe, cases, smoke):
    from app.concurrency import IOExecutor, active_io

    rng = random.Random(SEED)
    paths = list(product([("o03", None), ("o04", None), ("o04", "o03")], [3, 64], [True, False]))
    rows = []
    async with IOExecutor(4) as pool:
        context = active_io.set(pool)
        try:
            for trial in range(1 if smoke else 5):
                for (key, extra), count, parallel in rng.sample(paths, len(paths)):
                    result = await episode(probe, cases, key, extra, count, parallel)
                    rows.append({"trial": trial, **result})
        finally:
            active_io.reset(context)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("out", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(HERE))
    import probe
    sys.path.pop(0)
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}"], text=True
    ).strip()
    path = HERE / "cases.jsonl"
    cases = {item["key"]: item for item in map(json.loads, path.read_text().splitlines())}
    result = {"version": 1, "revision": revision, "seed": SEED, "io_workers": 4,
              "inputs_sha256": probe.fingerprint(path), "probe_sha256": probe.fingerprint(HERE / "probe.py"),
              "harness_sha256": probe.fingerprint(Path(__file__)), "python": platform.python_version(),
              "inference_usd": 0, "provider_tokens": 0, "provider_calls": 0, "browser_actions": 0}
    archive = subprocess.check_output(["git", "archive", revision, "backend", "scripts/benchmark_stage4_coordination.py"])
    with tempfile.TemporaryDirectory(prefix="adbot-replay-") as root:
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(root, filter="data")
        backend = Path(root) / "backend"
        sys.path[:0] = [str(backend), str(Path(root) / "scripts")]
        with chdir(backend):
            from benchmark_stage4_coordination import start
            engine = start(root)
            try:
                result["episodes"] = asyncio.run(measure(probe, cases, args.smoke))
            finally:
                engine.dispose()
    result["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with args.out.open("x") as out:
        json.dump(result, out, ensure_ascii=False, separators=(",", ":"))
        out.write("\n")


if __name__ == "__main__":
    main()
