"""Website completion requirements on observed data and a permissive simulated verifier."""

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
folder = tempfile.TemporaryDirectory(dir=Path.cwd(), prefix="agent-coverage-")
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite:///" + folder.name + "/bench.db",
                  ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo / "backend"))
from sqlalchemy import update
from app.agent.api import resolved_task_options
from app.agent.claim_review import completion_digest, publishable
from app.agent.contracts import Decision, TaskInput, Verification
from app.agent.planning import specification, initial_plan
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.config import settings
from app.db import AgentTask, AgentStep, Job, Lease, Base, Website, engine, transaction
from app.jobs import claim, make_job
from app.schemas import TargetConfig

try:
    from app.agent.outcomes import receipt_for
except ModuleNotFoundError:
    receipt_for = None

DOMAINS = ["observatory.example.org", "review.example.net", "review.example.edu"]
BASE = "https://" + DOMAINS[0]
PRICE = "The Marigold cabinet costs €52."
OTHER = "The Marigold cabinet has two hinged shelves."
PRICE_2 = "Our December catalogue gives the Marigold cabinet price as €52."
ENERGY = "The Cedar observatory is powered by solar panels."
SCHEDULE = "The Cedar observatory is open on Saturdays."
CAPACITY = "The Cedar tank has a current capacity of 120 litres."
AUXILIARY = "The Cedar observatory has a bronze sundial."
TWO = "What is the price of the Marigold cabinet? Use two independent sources."
JOINT = "Verify what powers the Cedar observatory and what are its opening days."
JOINT_SPLIT = ["What powers the Cedar observatory?", "What are its opening days?"]

CASES = [
    ("price", "What is the price of the Marigold cabinet?", [], [(0,PRICE)], [0], True),
    ("wrong_price_subject", "What is the price of the Marigold cabinet?", [], [(0,OTHER)], [0], False),
    ("price_not_selected", "What is the price of the Marigold cabinet?", [], [(0,PRICE),(0,OTHER)], [1], False),
    ("capacity", "What is the capacity of the Cedar tank?", [], [(0,CAPACITY)], [0], True),
    ("opening", "When does the Cedar observatory open?", [], [(0,SCHEDULE)], [0], True),
    ("opening_irrelevant", "When does the Cedar observatory open?", [], [(0,AUXILIARY)], [0], False),
    ("price_paraphrase", "How much does the Marigold cabinet cost?", [], [(0,PRICE)], [0], True),
    ("wrong_metric", "What is the weight of the Cedar telescope?", [], [(0,CAPACITY)], [0], False),
    ("two_independent_one", TWO, [], [(0,PRICE)], [0], False),
    ("two_independent_same_page", TWO, [], [(0,PRICE),(0,PRICE_2)], [0,1], False),
    ("two_independent_copies", TWO, [], [(0,PRICE),(1,PRICE)], [0], False),
    ("two_independent_second_unrelated", TWO, [], [(0,PRICE),(1,OTHER)], [0,1], False),
    ("two_independent_second_unused", TWO, [], [(0,PRICE),(1,PRICE_2)], [0], False),
    ("multiple_sources_one", "Verify the current capacity of the Cedar tank using multiple independent sources.",
        [], [(0,CAPACITY)], [0], False),
    ("cite_2_one", "What powers the Cedar observatory? Cite 2 different sources.", [], [(0,ENERGY)], [0], False),
    ("cite_2_both", "What powers the Cedar observatory? Cite 2 different sources.", [],
        [(0,ENERGY),(1,"The Cedar observatory uses a solar array to generate electricity.")], [0,1], True),
    ("cite_2_same_page", "What powers the Cedar observatory? Cite 2 different sources.", [],
        [(0,ENERGY),(0,"The Cedar observatory uses a solar array to generate electricity.")], [0,1], False),
    ("single_request_as_number", "What is the price of the Marigold cabinet? Cite 1 source.", [], [(0,PRICE)], [0], True),
    ("what_powers_wrong", "What powers the Cedar observatory?", [], [(0,AUXILIARY)], [0], False),
    ("what_powers_correct", "What powers the Cedar observatory?", [], [(0,ENERGY)], [0], True),
    ("joint_absent", JOINT, [], [(0,ENERGY)], [0], False),
    ("joint_unselected", JOINT, [], [(0,ENERGY),(0,SCHEDULE)], [0], False),
    ("joint_correct", JOINT, [], [(0,ENERGY),(0,SCHEDULE)], [0,1], True),
    ("split_absent", JOINT, JOINT_SPLIT, [(0,ENERGY)], [0], False),
    ("split_unselected", JOINT, JOINT_SPLIT, [(0,ENERGY),(0,SCHEDULE)], [0], False),
    ("split_correct", JOINT, JOINT_SPLIT, [(0,ENERGY),(0,SCHEDULE)], [0,1], True),
]

Base.metadata.create_all(engine)
with transaction() as session:
    site = Website(name="Synthetic catalog", owner="local", base_url=BASE+"/",
                   allowed_domains=DOMAINS, configuration=TargetConfig().model_dump())
    session.add(site)
    session.flush()
    site_id = site.id

def start(query, criteria):
    task = TaskInput(website_id=site_id, objective=query, success_criteria=criteria, memory_enabled=False, mode="autonomous")
    options = resolved_task_options(task, settings())
    with transaction() as session:
        job = make_job(session, session.get(Website,site_id))
        job.job_type="agent"
        spec=specification(query, task.success_criteria, options, DOMAINS)
        session.add(AgentTask(job_id=job.id, objective=query, mode=task.mode, options=options,
                              memory={"planning":initial_plan(spec, options["max_steps"])}))
    return AgentRunner(*claim())

def release(runner):
    with transaction() as session:
        job=session.get(Job,runner.id)
        job.status="cancelled"
        job.lease_until=0
        session.execute(update(Lease).where(Lease.token==runner.token).values(expires_at=0))

async def record(case, query, criteria, observations, selected, expected):
    runner=start(query,criteria)
    route=await runner.execution_route()
    runner.research_mode=route.name in {"research","informational","comparison"}
    assert runner.research_mode, route.name
    runner.comparison_mode=route.name=="comparison"
    runner.informational_mode=route.name=="informational"
    runner.recommendation_mode=False
    from app.agent.routing import factual_question, title_lookup, task_text_only
    runner.title_lookup_mode=runner.informational_mode and title_lookup(query)
    runner.factual_lookup=bool(runner.informational_mode and task_text_only(query,runner.options) and factual_question(query))
    runner.controller=SimpleNamespace(page=SimpleNamespace(url=BASE+"/"), tabs={}, active="main")
    calls=[]
    async def simulate(kind,payload,schema,*_,**kwargs):
        assert kind=="verify"
        calls.append(kind)
        proposed=payload["claims"]
        def cited(criterion):
            if criterion.startswith("Claim "):
                return proposed[int(criterion.split(":")[0].split()[1])-1]["evidence_ids"]
            return list(dict.fromkeys(k for row in proposed for k in row["evidence_ids"]))
        return Verification(complete=True, explanation="Permissive simulated model",
                            checks=[{"criterion":c,"met":True,"evidence_ids":cited(c)}
                                    for c in payload["success_criteria"]])
    runner.ask_model=simulate
    try:
        documents={}
        for domain, quote in observations:
            documents.setdefault(domain,[]).append(quote)
        for n,(domain,texts) in enumerate(documents.items(),1):
            url="https://"+DOMAINS[domain]+"/"
            title="Cedar Observatory" if "observatory" in texts[0] else "Marigold cabinet" if "Marigold" in texts[0] else "Cedar tank"
            observation={"url":url,"title":title,"headings":[title],"elements":[],"dialogs":[],"text":" ".join(texts),
                "http_status":200,"fingerprint":str(n),"screenshot_path":None,
                "research_chunks":[{"heading":title,"quote":text} for text in texts]}
            runner.controller.page.url=url
            await runner.prepare_plan(observation,deterministic=True)
            runner.rank_research(observation)
            with transaction() as session:
                step=AgentStep(job_id=runner.id, number=n, observation=observation, status="observed")
                session.add(step)
                session.flush()
                step_id=step.id
            await runner.save_research_observation(observation,step_id,runner.controller)
        available={row["quote"]:row["id"] for row in runner.memory["evidence"]}
        info={"id":case,"objective":query,"criteria":criteria or [query],"route":route.name,
              "observed":[[DOMAINS[n],text] for n,text in observations],
              "captured":list(available), "proposed":[observations[n][1] for n in selected],
              "expected_complete":expected, "simulated_calls":calls}
        claims=[{"text":observations[n][1],"evidence_ids":[available[observations[n][1]]]}
                for n in selected if observations[n][1] in available]
        actual=False
        if len(claims)!=len(selected):
            info.update(reason="Unobserved or rejected at initial capture")
        else:
            decision=Decision(decision="COMPLETE", observation="Read facts", reason="Check the facts",
                              confidence=1, expected_result="Supported conclusion", claims=claims)
            try:
                result=await runner.complete(decision)
            except ValueError as exc:
                info.update(reason=str(exc)[:130])
            else:
                runner.memory["completion_digest"]=completion_digest(result)
                await runner.checkpoint(runner.controller)
                with transaction() as session:
                    task=session.get(AgentTask,runner.id)
                    job=session.get(Job,runner.id)
                    confirmed=publishable(result,task.memory,require_receipt=True)
                    outcome=receipt_for(task,job,result,publishable=confirmed) if receipt_for is not None else None
                    info.update(publishable=confirmed,receipt=outcome)
                    actual=confirmed and (outcome is None or outcome["outcome"]=="verified_complete")
        return {**info, "actual_complete":actual, "pass":expected==actual}
    finally:
        release(runner)

async def run():
    async with IOExecutor(1) as io:
        scope=active_io.set(io)
        try:
            rows=[await record(*case) for case in CASES]
        finally:
            active_io.reset(scope)
    return {"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
            "python":sys.version.split()[0], "sqlite":sqlite3.sqlite_version,
            "environment":"disposable SQLite, synthetic DOM data, simulated verifier",
            "provider_calls":0, "browser_actions":0,"rows":rows}

try:
    print(json.dumps(asyncio.run(run()),indent=2))
finally:
    engine.dispose()
    folder.cleanup()

