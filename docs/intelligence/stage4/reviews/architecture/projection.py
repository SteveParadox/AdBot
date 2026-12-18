"""Check whether a count of qualifying identities establishes the requested output."""

import asyncio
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
folder = tempfile.TemporaryDirectory(dir=Path.cwd(), prefix="projection-")
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite:///" + folder.name + "/bench.db",
                  ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(repo/"backend"))

from sqlalchemy import update
from app.agent.api import resolved_task_options
from app.agent.claim_review import completion_digest, publishable
from app.agent.contracts import Decision, TaskInput
from app.agent.planning import guard, initial_plan, specification
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.config import settings
from app.db import AgentTask, AgentStep, Base, Job, Lease, Website, engine, transaction
from app.jobs import claim, make_job
from app.schemas import TargetConfig
try:
    from app.agent.outcomes import receipt_for
except ModuleNotFoundError:
    receipt_for=None

BASE="https://register.example.org/"
DOMAINS=["register.example.org"]
LABELS=["Name","Description","Region","Public Email"]
NAMES="List 2 businesses making batteries in Delta. Include Name."
MAIL="List 2 businesses making batteries in Delta. Include Name and Public Email."
DRAFT="List 2 businesses making batteries in Delta, identify their public email addresses and prepare personalized outreach drafts. Do not send anything."
LONG="List 100 businesses in Delta that manufacture batteries, verify eligibility, identify public business email addresses and prepare personalized outreach drafts. Do not send anything."
MAIL_ONLY="List 2 businesses making batteries in Delta. Include Name and Public Email. Do not send anything."
MONITOR="List 2 businesses making batteries in Delta. Check again and report only verified changes."
SOURCE="List 2 businesses making batteries in Delta from multiple sources."
CASES=[
    ("names",NAMES,[],2,[1],True,True),("short",NAMES,[],1,[1],True,False),
    ("email_ok",MAIL,[],2,[1,4],True,True), ("email_omitted",MAIL,[],2,[1],True,False),
    ("email_unavailable",MAIL,[],2,[1],False,False), ("email_ok_unsent",MAIL_ONLY,[],2,[1,4],True,True),
    ("absent_drafts",DRAFT,[],2,[1,2,3,4],True,False),
    ("absent_drafts_contacts",DRAFT,[],2,[1,2,3],False,False),
    ("separate_drafts",NAMES,["Return business names.","Prepare an outreach draft for each business. Do not send."],
     2,[1,2,3,4],True,False),
    ("one_pass",MONITOR,[],2,[1,2,3],True,False),
    ("one_source",SOURCE,[],2,[1,2,3],True,False),
    ("100_names_missing_drafts", LONG, [],100,[1,2,3,4],True,False),
]
Base.metadata.create_all(engine)
with transaction() as session:
    site=Website(name="Synthetic directory",owner="local",base_url=BASE,allowed_domains=DOMAINS,
                 configuration=TargetConfig().model_dump())
    session.add(site)
    session.flush()
    site_id=site.id

async def probe(case,objective,criteria,count,projection,mail,expected):
    task=TaskInput(website_id=site_id,objective=objective,success_criteria=criteria,mode="autonomous",memory_enabled=False)
    options=resolved_task_options(task,settings())
    with transaction() as session:
        job=make_job(session,session.get(Website,site_id))
        job.job_type="agent"
        spec=specification(objective,task.success_criteria,options,DOMAINS)
        session.add(AgentTask(job_id=job.id,objective=objective,mode=task.mode,options=options,
                              memory={"planning":initial_plan(spec,options["max_steps"])}))
    runner=AgentRunner(*claim())
    calls=[]
    info={"id":case,"objective":objective,"criteria":criteria or [objective],"expected_complete":expected,
          "observed_count":count,"observed_fields":LABELS[:4 if mail else 3],
          "selected_columns":[LABELS[j-1] for j in projection],"simulated_calls":calls}
    async def model(kind,payload,schema,**kw):
        calls.append(kind)
        if kind=="classify":
            decisions=[]
            for row in payload["records"]:
                idx=next(k for k,text in enumerate(row["excerpts"],1) if "manufactures batteries" in text)
                decisions.append({"id":row["id"],"classification":"match","evidence":idx})
            return schema(records=decisions)
        assert kind=="verify"
        return schema(complete=True,explanation="Optimistic verifier",checks=[
            {"criterion":criterion,"met":True,"evidence_ids":[e["id"] for e in payload["evidence"]]}
            for criterion in payload["success_criteria"]])
    runner.ask_model=model
    def decision(action,**args):
        return Decision(decision=action,reason="Check businesses",observation="Company listing",
                        expected_result="Supported business records",confidence=1,**args)
    try:
        route=await runner.execution_route()
        info["route"]=route.name
        if route.name!="enumeration":
            return {**info,"unsupported":True}
        runner.enumeration_mode=True
        runner.research_mode=False
        group={"id":1,"kind":"row","label":"Delta businesses","observed_count":count,
               "truncated":False,"context":[],"static_table":True,"records":[]}
        for n in range(1,count+1):
            cells=[f"Plant {n}",f"Plant {n} manufactures batteries in Delta.", "Delta", f"contact{n}@plant.example.org"]
            group["records"].append({"segments":[{"label":label,"value":value}
                                     for label,value in zip(info["observed_fields"],cells)]})
        controller=SimpleNamespace(tabs={},active="main",page=SimpleNamespace(url=BASE),
                                   observer=SimpleNamespace(structural_groups={1:group}))
        runner.controller=controller
        observed={"url":BASE,"record_groups":[{"id":1}],"http_status":200}
        await runner.prepare_plan(observed,deterministic=True)
        capture=decision("CAPTURE_RECORDS",capture={"group":1,"identity":1,"fields":[
            {"name":LABELS[i-1],"position":i} for i in projection]})
        guard(runner.memory["planning"],capture,observed)
        with transaction() as session:
            step=AgentStep(job_id=runner.id,number=1,observation=observed,decision=capture.model_dump(),
                           status="succeeded")
            session.add(step)
            session.flush()
            step_id=step.id
        runner.capture_records(capture,observed,controller,step_id)
        await runner.checkpoint(controller)
        await runner.prepare_plan(observed,deterministic=True)
        done=decision("COMPLETE",claims=[{"text":"Delta businesses","evidence_ids":[f"capture-{step_id}"]}])
        guard(runner.memory["planning"],done,observed)
        result=await runner.complete(done)
        runner.memory["completion_digest"]=completion_digest(result)
        await runner.checkpoint(controller)
        with transaction() as session:
            task=session.get(AgentTask,runner.id)
            job=session.get(Job,runner.id)
            accepted=publishable(result,task.memory,require_receipt=True)
            outcome=receipt_for(task,job,result,publishable=accepted) if receipt_for else None
        actual=accepted and (not outcome or outcome["outcome"]=="verified_complete")
        records=result.get("structured_records") or []
        return {**info,"actual_complete":actual,"pass":expected==actual,
                "receipt":outcome,"records":len(records),"answer_fields":list(records[0]["fields"]) if records else [],
                "drafts":len((result.get("report") or {}).get("drafts",[])), "answer_claims":len(result["claims"]),
                "has_recheck":bool((result.get("report") or {}).get("rechecked")),
                "result_keys":sorted(result.keys())}
    except (RuntimeError, ValueError) as exc:
        return {**info,"actual_complete":False,"pass":not expected,"reason":str(exc)[:150]}
    finally:
        with transaction() as session:
            job=session.get(Job,runner.id)
            job.status="cancelled"
            job.lease_until=0
            session.execute(update(Lease).where(Lease.token==runner.token).values(expires_at=0))

async def main():
    async with IOExecutor(1) as io:
        scope=active_io.set(io)
        try:
            rows=[await probe(*case) for case in CASES]
        finally:
            active_io.reset(scope)
    return {"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
            "python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,
            "environment":"synthetic in-memory table, disposable SQLite, optimistic simulated verifier",
            "provider_calls":0,"browser_actions":0,"rows":rows}

try:
    print(json.dumps(asyncio.run(main()),indent=2))
finally:
    engine.dispose()
    folder.cleanup()
