"""Compare coarse strategy and authority choices, without any actual browser or model."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

for key in list(os.environ):
    if key.startswith("ADBOT_"):
        del os.environ[key]
os.environ.update(ADBOT_API_KEYS=secrets.token_hex(28), ADBOT_DATABASE_URL="sqlite://",
                  ADBOT_AI_PROVIDER="disabled", ADBOT_MEMORY_ENABLED="false")
repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo/"backend"))
from app.agent.routing import select_route
from app.agent.api import resolved_task_options
from app.agent.contracts import TaskInput
from app.agent.budgeting import adaptive_budget
from app.agent.planning import initial_plan, specification
from app.research.contracts import Question, route
from app.config import settings
from app.cognition.solver import solve

CASES = [
    ("legacy_inventory", "Give me a comprehensive list of conversational AI platforms."),
    ("inventory", "Collect all industrial temperature controllers."),
    ("broad_draft", "Find 100 businesses in Delta that manufacture batteries, verify eligibility, identify their public email addresses and prepare personalized outreach drafts. Do not send anything."),
    ("literal_draft", "Find 100 businesses across multiple pages where Region is Delta and Product is batteries. Include Name, Region, Product and Public Email. Prepare personalized outreach drafts about Product. Do not send anything."),
    ("literal_monitor", "List 12 stations where Status is Active. Include Station, Status and Level. Check again once and report verified changes."),
    ("scholarships", "Find 5 scholarships available for undergraduate engineering students in Kenya and verify deadlines."),
    ("software", "Compare Aspen and Marigold on price and features."),
    ("calculator", "Calculate 145 * 27."),
    ("calculator_direct", "Calculate 145 * 27"),
    ("download", "Download the latest guide for installing the software."),
    ("research", "What is the service interval of the Cedar microscope?"),
    ("source_request", "What powers the observatory? Cite two independent sources."),
    ("business_export", "Find 20 business addresses. Export as CSV."),
    ("task_controls", "Prepare a draft summary. Never send it."),
]
rows=[]
for name, objective in CASES:
    data=TaskInput(website_id="site", objective=objective, mode="autonomous")
    options=resolved_task_options(data,settings())
    chosen=select_route(objective,options)
    spec=specification(objective, data.success_criteria, options,["north.example.org"])
    plan=initial_plan(spec,options["max_steps"])
    budget=adaptive_budget(objective,chosen,options,started_at=1000,duration=600)
    answer=solve(objective)
    intent,mode=route(Question(question=objective),[])
    rows.append({"id":name, "objective":objective,"website_route":chosen.name,"inventory_type":chosen.entity,
                 "initial_plan_route":plan["route"],"website_quantity":spec.get("quantity"),
                 "steps":budget["max_steps"],"calls":budget.get("max_model_calls"),"tier":budget["tier"],
                 "duration":budget["deadline"]-1000,"tokens":budget["max_tokens"],
                 "public_research_mode":mode,"public_research_intent":intent,
                 "calculator_status":answer and answer["status"]})
print(json.dumps({"revision":subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip(),
                  "python":sys.version.split()[0],"browser_actions":0,"provider_calls":0,"rows":rows},indent=2))

