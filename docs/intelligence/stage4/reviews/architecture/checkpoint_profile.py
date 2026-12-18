"""AgentRunner checkpoint and repeated plan preparation on disposable SQLite."""

import asyncio
import json
from math import ceil
import os
from pathlib import Path
import secrets
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

for key in list(os.environ):
    if key.startswith("ADBOT_"):
        del os.environ[key]
folder = tempfile.TemporaryDirectory(dir=Path.cwd(), prefix="checkpoint-")
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite:///" + folder.name + "/bench.db",
                  ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo / "backend"))

from sqlalchemy import event
from app.agent.api import create_task
from app.agent.contracts import TaskInput
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.config import settings
from app.db import AgentTask, Base, Website, engine, transaction
from app.jobs import claim
from app.schemas import TargetConfig

URL = "https://orchard.example.org/list"
OBSERVED = {"url":URL, "title":"Equipment", "headings":["Equipment catalogue"]}
CONTROLLER = SimpleNamespace(tabs={}, active="main")
Base.metadata.create_all(engine)
with transaction() as session:
    site = Website(name="Synthetic orchard", owner="local", base_url=URL,
                   allowed_domains=["orchard.example.org"], configuration=TargetConfig().model_dump())
    session.add(site)
    session.flush()
    site_id = site.id
task = TaskInput(website_id=site_id, objective="List all products.", memory_enabled=False, mode="autonomous")
create_task(task, "local", idempotency_key=None)
runner = AgentRunner(*claim())

stat = {}
@event.listens_for(engine, "before_cursor_execute")
def count(conn, cursor, statement, parameters, context, many):
    stat["queries"] = stat.get("queries",0) + 1
    if statement.startswith("UPDATE agent_tasks SET memory="):
        stat["writes"] = stat.get("writes",0) + 1
        stat["json_bytes"] = stat.get("json_bytes",0) + len(parameters[0].encode())

def storage():
    with transaction() as session:
        return session.get(AgentTask, runner.id).memory.get("adaptive_budget")

def setup_budget():
    with transaction() as session:
        store=session.get(AgentTask, runner.id)
        updated = {**store.memory["adaptive_budget"], "max_steps":2}
        store.memory={**store.memory, "adaptive_budget":updated}
        return updated

async def check_budget():
    if storage() is None:
        return {"available":False}
    before = storage()
    tighter = setup_budget()
    try:
        await runner.prepare_plan(OBSERVED, deterministic=True)
    except (ValueError, RuntimeError, TimeoutError, InterruptedError, PermissionError, asyncio.CancelledError) as exc:
        failure = type(exc).__name__
    else:
        failure = None
    after = storage()
    return {"available":True,"initial_steps":before["max_steps"], "committed_steps":tighter["max_steps"],
            "retained_steps":after["max_steps"],"stopped":failure,"passed":after==tighter}

def records(count):
    return {str(n):{"id":str(n),"name":f"Instrument {n}", "category":"Equipment", "step_id":1+n//100,
                    "quote":f"Instrument {n} " + "measures ambient humidity under stable conditions. "*8,
                    "classification":"unknown","source_url":URL} for n in range(count)}

def summarize(calls):
    def statistic(k):
        values = sorted(x.get(k,0) for x in calls)
        return {"total":round(sum(values),4), "median":median(values), "p95":values[ceil(.95*len(values))-1]}
    return {k:statistic(k) for k in ("queries","writes","json_bytes","thread_cpu_ms","process_cpu_ms","wall_ms")}

async def measure(count, changed):
    runner.memory["directory"]={"records":records(count), "pages":[], "source_relevance":True}
    size = len(json.dumps(runner.memory["directory"]).encode())
    assert size <= settings().agent_collection_max_bytes and count <= settings().agent_collection_max_rows
    await runner.prepare_plan(OBSERVED, deterministic=True)
    await runner.checkpoint(CONTROLLER)
    samples=[]
    for index in range(10):
        # A typical step updates planning and recent actions. Measure the two
        # existing writes separately. Exclude actions, observers and model time.
        if changed:
            runner.memory["planning"]["last_observation"] = {**OBSERVED,"step":index}
        sample = {}
        for phase in ("prepare", "checkpoint"):
            stat.clear()
            run, cpu, thread = time.monotonic_ns(), time.process_time_ns(), time.thread_time_ns()
            if phase=="prepare":
                await runner.prepare_plan(OBSERVED, deterministic=True)
            else:
                runner.memory["recent_actions"].append({"action":"OBSERVE","step":index})
                await runner.checkpoint(CONTROLLER)
            sample[phase] = {**stat, "thread_cpu_ms":round((time.thread_time_ns()-thread)/1e6,4),
                             "process_cpu_ms":round((time.process_time_ns()-cpu)/1e6,4),
                             "wall_ms":round((time.monotonic_ns()-run)/1e6,4)}
        samples.append(sample)
    return {"changed_before_prepare":changed,"record_count":count, "directory_bytes":size,"iterations":len(samples),
            "stats":{phase:summarize([x[phase] for x in samples]) for phase in ("prepare","checkpoint")},
            "samples":samples}

async def run():
    async with IOExecutor(1) as pool:
        scope = active_io.set(pool)
        try:
            return {"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
                    "python":sys.version.split()[0], "sqlite":sqlite3.sqlite_version,
                    "browser_actions":0,"provider_calls":0, "io_workers":1,
                    "panels":[await measure(n,changed) for n in (0,300,1500) for changed in (False,True)],"tightening":await check_budget()}
        finally:
            active_io.reset(scope)

try:
    print(json.dumps(asyncio.run(run()),indent=2))
finally:
    engine.dispose()
    folder.cleanup()

