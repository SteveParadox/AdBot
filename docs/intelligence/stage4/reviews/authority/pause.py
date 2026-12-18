"""Validate post-verification pause before resuming/cancelling. No model or browser."""
import argparse
import asyncio
import contextlib
import hashlib
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

import replay as lab


def snapshot(jid, token):
    with lab.transaction() as s:
        job, task = s.get(lab.Job, jid), s.get(lab.AgentTask, jid)
        lease = s.get(lab.Lease, "execution:" + jid)
        events = [e.event_type for e in s.scalars(lab.select(lab.AutomationEvent).where(lab.AutomationEvent.job_id == jid))]
        now = time.time()
        return {
            "status": job.status, "job_active": job.lease_until > now and job.lease_token == token,
            "execution_active": bool(lease and lease.token == token and lease.expires_at > now),
            "published": bool(task.result), "receipts": events.count("goal_verified"),
            "outcome": job.execution_state.get("objective_outcome", {}).get("outcome"),
        }


async def scenario(source, action):
    lab.local_policy({})
    jid = lab.new_task()
    owner = lab.jobs.claim()
    assert owner[0] == jid
    calls, paused = [], asyncio.Event()
    async def fake_run(runner):
        calls.append("synthetic_observation")
        result = await lab.complete(runner)
        calls.append("verified")
        runner.memory["completion_digest"] = lab.review.completion_digest(result)
        await runner.checkpoint(runner.controller)
        runner.verified_result = result
        with lab.transaction() as s:
            if source == "job":
                s.get(lab.Job, jid).pause_requested = True
            else:
                s.get(lab.AutomationControl, 1).policy = {"paused": True}
        paused.set()

    with patch.object(lab.AgentRunner, "run", fake_run):
        task = asyncio.create_task(lab.worker.execute(*owner))
        try:
            await asyncio.wait_for(paused.wait(), 6)
            deadline = time.monotonic() + 1.8
            while not task.done() and time.monotonic() < deadline:
                if snapshot(*owner)["status"] == "paused":
                    break
                await asyncio.sleep(.025)
            # Hold the pause for longer than a control polling period.
            await asyncio.sleep(.3)
            waiting = snapshot(*owner)
            duplicate_rejected = False
            if waiting["job_active"] and waiting["execution_active"]:
                duplicate = asyncio.create_task(lab.worker.execute(*owner))
                done, _ = await asyncio.wait({duplicate}, timeout=1)
                if done:
                    await duplicate
                    duplicate_rejected = calls.count("synthetic_observation") == 1
                else:
                    duplicate.cancel()
                    await asyncio.gather(duplicate, return_exceptions=True)
            with lab.transaction() as s:
                job = s.get(lab.Job, jid)
                if action == "cancel":
                    job.cancel_requested = True
                elif source == "job":
                    job.pause_requested = False
                else:
                    s.get(lab.AutomationControl, 1).policy = {}
            done, _ = await asyncio.wait({task}, timeout=4)
            timed_out = not done
            if done:
                await task
            final = snapshot(*owner)
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            lab.local_policy({})
            lab.close_fixture(jid)
    expected = "completed" if action == "resume" else "cancelled"
    passed = (waiting["status"] == "paused" and waiting["job_active"] and waiting["execution_active"]
              and not waiting["published"] and waiting["receipts"] == 0 and not timed_out
              and duplicate_rejected and calls == ["synthetic_observation", "verified"]
              and final["status"] == expected and not final["job_active"] and not final["execution_active"]
              and final["published"] == (action == "resume") and final["receipts"] == int(action == "resume"))
    return {"source": source, "action": action, "waiting": waiting, "duplicate_rejected": duplicate_rejected,
            "calls": calls, "final": final, "timed_out": timed_out, "passed": passed}


async def run():
    return [await scenario(source, action) for source in ("job", "policy") for action in ("resume", "cancel")]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tree", type=Path)
    cli.add_argument("--database", choices=["sqlite", "postgres"], default="sqlite")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    tree = args.tree.resolve()
    result = {"checkout": tree.name, "database": args.database, "harness": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "lab": hashlib.sha256(Path(lab.__file__).read_bytes()).hexdigest()}
    with tempfile.TemporaryDirectory(prefix="review-pause-") as temp:
        tmp = Path(temp)
        (tmp/"run").mkdir()
        with contextlib.chdir(tmp/"run"), lab.database_url(args.database, tmp) as url:
            result["schema"] = lab.bootstrap(tree, tmp, url)
            try:
                result["scenarios"] = asyncio.run(run())
            finally:
                lab.engine.dispose()
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps([(r["source"], r["action"], r["passed"]) for r in result["scenarios"]]))
