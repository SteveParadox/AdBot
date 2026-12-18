"""Does the final-step choice survive the ordinary routed loop? Synthetic browser and verifier."""

import asyncio
from contextlib import nullcontext
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace

for key in list(os.environ):
    if key.startswith("ADBOT_"):
        del os.environ[key]
folder = tempfile.TemporaryDirectory(dir=Path.cwd(),prefix="final-")
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite:///" + folder.name + "/bench.db",
                  ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(repo/"backend"))
from sqlalchemy import select, update
from app.agent.api import resolved_task_options
from app.agent.claim_review import publishable
from app.agent.contracts import TaskInput
from app.agent.planning import specification, initial_plan
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.config import settings
from app.db import AgentTask, AgentStep, Job, Lease, Base, Website, engine, transaction
from app.jobs import claim, make_job
from app.schemas import TargetConfig

BASE="https://display.example.org/"
DOMAINS=["display.example.org"]
CASES=[
    ("inspection", "Recommend a microscope for industrial inspection.",
     "For industrial inspection, the Aster microscope offers high resolution but limited field of view.",
     "Industrial inspection microscopes"),
    ("transport", "Recommend a bicycle for urban transport.",
     "For urban transport, the Linden bicycle has a light frame but no luggage rack.",
     "Urban transport bicycles"),
    ("backup", "Recommend a battery for emergency lighting.",
     "For emergency lighting, the Fern battery has long service life but requires a separate charger.",
     "Emergency lighting batteries"),
]

Base.metadata.create_all(engine)
with transaction() as session:
    site=Website(name="Synthetic catalogue",owner="local",base_url=BASE,
                 allowed_domains=DOMAINS,configuration=TargetConfig().model_dump())
    session.add(site)
    session.flush()
    site_id=site.id

class Controller:
    def __init__(self, title, text, link):
        self.page=SimpleNamespace(url=BASE)
        self.engine=SimpleNamespace(trace=[],dispatch_started=False,phase=lambda *a,**kw:nullcontext())
        self.observer=SimpleNamespace(sanitize=lambda v:v,safe_text=lambda v:v)
        self.tabs={}
        self.active="main"
        self.title=title
        self.text=text
        self.link=link
        self.actions=[]
        self.reads=0

    async def navigate(self, url):
        assert url==BASE

    async def act(self, decision, *args, **kwargs):
        self.actions.append(decision.decision)
        assert decision.decision=="NAVIGATE" and decision.url==BASE+"catalog"
        self.page.url=decision.url
        return {}

    def needs_review(self,*args):
        return False

    async def observe(self,**kwargs):
        self.reads+=1
        link={"element_id":"e1", "role":"link","href":BASE+"catalog","name":self.title,
              "visible":True,"actionable":True, "context":{}}
        links = [link] if self.link and self.page.url==BASE else []
        return {"url":self.page.url,"title":self.title,"headings":[self.title],"elements":links,"dialogs":[],
                "text":self.text, "http_status":200, "fingerprint":self.page.url, "screenshot_path":None,
                "research_chunks":[{"quote":self.text,"heading":self.title}]}

async def record(case, query, text, title, link, steps):
    data=TaskInput(website_id=site_id, objective=query, mode="autonomous",max_steps=steps,memory_enabled=False)
    options=resolved_task_options(data,settings())
    with transaction() as session:
        job=make_job(session,session.get(Website,site_id))
        job.job_type="agent"
        spec=specification(query,data.success_criteria,options,DOMAINS)
        session.add(AgentTask(job_id=job.id,objective=query,mode=data.mode,options=options,
                              memory={"planning":initial_plan(spec,steps)}))
    runner=AgentRunner(*claim())
    route=await runner.execution_route()
    assert route.name=="research"
    runner.research_mode=True
    runner.controller=controller=Controller(title,text,link)
    if hasattr(runner,"persist_resolved_budget"):
        runner.persist_resolved_budget(route)
    calls=[]
    async def simulate(kind,payload,schema,*_,**kwargs):
        calls.append(kind)
        if kind=="synthesize":
            assert payload["evidence"][0]["quote"]==text
            return schema(claims=[{"text":text,"evidence_ids":[payload["evidence"][0]["id"]]}])
        if kind=="verify":
            return schema(complete=True,explanation="Simulated",checks=[
                {"criterion":c,"met":True,"evidence_ids":[payload["evidence"][0]["id"]]}
                for c in payload["success_criteria"]])
        raise AssertionError(kind)
    async def policy(url):
        # Only synthetic observed URLs can be acted on. No transport.
        assert url==BASE+"catalog"
        return runner.policy.check(url)
    runner.ask_model=simulate
    runner.permitted=policy
    error=None
    try:
        await runner.execute_routed_steps(controller, route, True)
    except (RuntimeError, ValueError) as exc:
        error=str(exc)[:160]
    with transaction() as session:
        task=session.get(AgentTask,runner.id)
        live=publishable(getattr(runner,"verified_result",None),task.memory,require_receipt=True)
        steps_taken=session.scalars(select(AgentStep).where(AgentStep.job_id==runner.id).order_by(AgentStep.number)).all()
        trace=[(step.decision.get("decision"),step.status) for step in steps_taken]
        job=session.get(Job,runner.id)
        job.status="cancelled"
        job.lease_until=0
        session.execute(update(Lease).where(Lease.token==runner.token).values(expires_at=0))
    return {"id":case,"objective":query,"quote":text,"link":link,"max_steps":steps,
            "chosen_strategy":runner.memory["planning"].get("strategy"),
            "simulated_calls":calls,"synthetic_actions":controller.actions,"observer_reads":controller.reads,
            "steps":trace,"publishable":live,"error":error}

async def main():
    async with IOExecutor(1) as io:
        token=active_io.set(io)
        try:
            rows=[await record(*case,link,steps) for case in CASES for steps in [1,2] for link in [False,True]]
        finally:
            active_io.reset(token)
    return {"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
            "python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,
            "environment":"disposable SQL, simulated observations, navigation, synthesis and verification",
            "real_provider_calls":0,"real_browser_actions":0,"rows":rows}

try:
    print(json.dumps(asyncio.run(main()),indent=2))
finally:
    engine.dispose()
    folder.cleanup()
