"""Verify the interruption finding with the production AgentRunner and real SQLite task rows."""

import argparse
import asyncio
import hashlib
import io
import json
import pathlib
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import asynccontextmanager
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from compare import BASELINE, CANDIDATE, git

# stage, wire response, number of requests, final prompt and completion tokens
CASES = {
    "completed": ("normal", 200, 1, 17, 6),
    "during_shared_admission": ("reserve", 200, 0, 0, 0),
    "during_task_admission": ("task_reserve", 200, 0, 0, 0),
    "during_shared_settlement": ("settle", 200, 1, 17, 6),
    "during_shared_refund": ("settle", 422, 1, 0, 0),
    "during_task_settlement": ("task_settle", 200, 1, 17, 6),
}


async def episode(name):
    import probe
    from app.agent import runner
    from app.db import AgentTask, Job, Website, uid

    start = time.perf_counter_ns()
    stage, status, count, prompt, completion = CASES[name]
    cfg = probe.settings()
    cfg.ai_provider = cfg.ai_provider_order = "groq"
    cfg.groq_base_url = "https://a.invalid/v1"
    cfg.ai_model = "openai/gpt-oss-probe"
    cfg.ai_max_output_tokens = 800
    cfg.ai_retries = 0
    token = secrets.token_hex(16)
    web_id, job_id = uid(), uid()
    snapshot = dict(base_url="https://fixture.invalid", allowed_domains=["fixture.invalid"],
                    configuration={"max_duration_seconds": 300})
    with probe.transaction() as session:
        session.execute(probe.delete(probe.ProviderQuota))
        session.add(Website(id=web_id, name="Synthetic", owner="fixture", **snapshot))
        session.flush()
        session.add(Job(id=job_id, owner="fixture", website_id=web_id, job_type="agent", status="running",
                        snapshot=snapshot, started_at=time.time(), lease_until=time.time() + 300,
                        lease_token=token))
        session.flush()
        session.add(AgentTask(job_id=job_id, objective="Read the page title", mode="autonomous",
                              options={"max_steps": 20, "max_tokens": 32000}))
    agent = runner.AgentRunner(job_id, token)
    execute = probe.concurrency.database_call
    delivered, dispatched = [], []

    async def after_commit(function, *args, **kwargs):
        result = await execute(function, *args, **kwargs)
        phase = function.__name__
        if function == agent.account:
            phase = "task_reserve" if args[3] else "task_settle"
        if phase == stage and not delivered:
            delivered.append(phase)
            request.cancel()
            await asyncio.sleep(0)
        return result

    async def dispatch(request):
        dispatched.append(request.url.host == "a.invalid")
        return probe.response("ok" if status == 200 else (422, probe.BAD_FEATURE), False)

    @asynccontextmanager
    async def clients(providers, **kwargs):
        async with probe.httpx.AsyncClient(transport=probe.httpx.MockTransport(dispatch), trust_env=False) as client:
            yield [client]

    with patch.object(probe.model, "model_clients", clients), patch.object(
        runner, "database_call", after_commit
    ), patch.object(probe.concurrency, "database_call", after_commit):
        request = asyncio.create_task(agent.ask_model("route", {"objective": agent.objective}, probe.Answer))
        try:
            result = await request
            outcome = "ok" if result.status == "ok" else "other"
        except (Exception, asyncio.CancelledError) as exc:
            outcome = type(exc).__name__
    with probe.transaction() as session:
        task = session.get(AgentTask, job_id)
        ledger = [task.model_calls, task.prompt_tokens, task.completion_tokens]
        row = session.get(probe.ProviderQuota, probe.provider_quota.identity(cfg.groq_base_url, ""))
        quota = [row.requests, row.tokens] if row else [0, 0]
    checks = {
        "outcome": outcome == ("ok" if stage == "normal" else "CancelledError"),
        "fault_injected": delivered == ([] if stage == "normal" else [stage]),
        "wire": dispatched == [True] * count,
        "task_tokens": ledger[1:] == [prompt, completion],
        "shared_quota": quota == [count, prompt + completion],
    }
    return dict(name=name, trigger=delivered, outcome=outcome, task=ledger, quota=quota, wire_count=len(dispatched),
                elapsed_ms=round((time.perf_counter_ns() - start) / 1e6, 3),
                failed_checks=[key for key, passed in checks.items() if not passed])


async def worker():
    print(json.dumps([await episode(name) for name in CASES]))


def run(sha):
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
    samples = json.loads(result.stdout)
    assert [sample["name"] for sample in samples] == list(CASES)
    passed = sum(not sample["failed_checks"] for sample in samples)
    print(sha, passed, "of", len(CASES))
    for row in samples:
        print(row["name"], row["outcome"], row["task"], row["quota"], row["wire_count"], row["failed_checks"])
    return dict(revision=sha, app_tree=git("rev-parse", sha + ":backend/app").decode().strip(),
                passed=passed, total=len(CASES), samples=samples)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("revision", nargs="*", default=[BASELINE, CANDIDATE])
    args = parser.parse_args()
    if args.worker:
        asyncio.run(worker())
    else:
        result = dict(
            protocol="provider-durable-v1",
            source_sha256={f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
                           for f in ("probe.py", "compare.py", "durable.py")},
            results=[run(rev) for rev in args.revision],
        )
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=1)
            stream.write("\n")


if __name__ == "__main__":
    main()
