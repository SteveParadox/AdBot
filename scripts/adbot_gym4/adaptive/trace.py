"""Commissioning traces with synthetic content and the real loopback worker.

The scripted provider tests the enforcement boundary. It cannot measure model quality.
"""

import argparse
import asyncio
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .lab import Site, admit, application, execute_queued, serve

OBJECTIVE = "List all thermal tools."
BACKGROUND = ("The design notes contain an introduction, a brief history and an index of editions. " * 10)
# Observations and reference labels stay in the evaluator. A new name per position.
CASES = (
    ("literal", "Aster is a thermal tool.", "Thermal", "match", "unknown"),
    ("denied", "Aster is not a thermal tool. The label denotes a former department.", "Thermal", "excluded", "unknown"),
    ("translated", "Aster is an instrument for measuring heat.", "", "match", "match"),
    ("neutral", "Information is only available on request.", "", "unknown", "unknown"),
    ("wrong_exclusion", "Aster is a thermal tool designed for process monitoring.", "", "match", "excluded"),
    ("context", BACKGROUND + "Aster is a thermal tool for controlled measurement.", "", "match", "unknown"),
    ("recovered", "Aster is a thermal tool.", "Thermal", "match", "unknown"),
)


def signature(value):
    return sha256(value.encode()).hexdigest()[:16]


def card(name, text, category):
    return (f'<article><h2><a href="/{name}">{name}</a></h2>'
            f'<span class="category">{escape(category)}</span><p>{escape(text)}</p></article>')


def simulate(site, request):
    text = request["messages"][1]["content"]
    payload = json.loads(text if isinstance(text, str) else text[0]["text"])
    records = []
    for row in payload.get("records", ()):
        proposed = site.proposal if row.get("name") == "Aster" else "match"
        records.append(dict(id=row["id"], classification=proposed, evidence=0 if proposed == "unknown" else 1))
    reply = dict(records=records)
    site.wire.append(dict(purpose=payload.get("purpose"), objective=payload.get("objective"),
                          entity=payload.get("entity"), records=payload.get("records", []), reply=reply))
    return reply


async def trace(args):
    from sqlalchemy import select
    rows = []
    with TemporaryDirectory() as temp, serve(Site()) as web, serve(Site(model=simulate)) as model:
        with application(args.app / "backend", Path(temp), provider=model.address,
                         env={"ADBOT_FIXTURE_PORT": web.address.rsplit(":", 1)[1]}) as client:
            from app.db import AgentTask, AgentStep, Job, transaction

            for kind, text, category, truth, proposal in CASES:
                model.wire.clear()
                model.proposal = proposal
                web.events.clear()
                page = (f"<main><h1>Tools</h1><p>2 tools</p><section>{card('Aster', text, category)}"
                        + card("Bay", "Bay is a thermal tool with a numeric display.", "Thermal") + "</section></main>")
                web.pages = {"/": page}
                response, preview = admit(client, web.address, OBJECTIVE)
                if response.status_code != 201:
                    rows.append(dict(case=kind, status="not_admitted", code=response.status_code))
                    continue
                task_id = response.json()["id"]
                runs = await execute_queued(task_id, interrupt_after=1 if kind == "recovered" else None)
                published = client.get(f"/api/agent/tasks/{task_id}").json()
                with transaction() as session:
                    task = session.get(AgentTask, task_id)
                    job = session.get(Job, task_id)
                    steps = session.scalars(select(AgentStep).where(AgentStep.job_id == task_id)
                                            .order_by(AgentStep.number)).all()
                    stored = list(task.memory.get("directory", {}).get("records", {}).values())
                    checked = next((x for x in stored if x["name"] == "Aster"), {})
                    obs = [r for step in steps for r in (step.observation.get("directory") or {}).get("rows", [])
                           if r["name"] == "Aster"]
                    result = published.get("result", {})
                    rows.append(dict(case=kind, expected=truth, **runs,
                                     submitted=OBJECTIVE, preview=preview.json().get("specification", {}).get("objective"),
                                     saved=task.objective, route=task.memory.get("execution_route", {}).get("entity"),
                                     original_chars=len(text), original_hash=signature(text),
                                     observations=[dict(description_chars=len(r["description"]), quote_chars=len(r["quote"]),
                                                        description_hash=signature(r["description"])) for r in obs],
                                     model=list(model.wire), calls=task.model_calls, input_tokens=task.prompt_tokens,
                                     output_tokens=task.completion_tokens, decision=checked.get("classification"),
                                     method=checked.get("method"), id=signature(checked.get("id", "")),
                                     verification=result.get("verification", {}).get("complete"),
                                     status=published["status"], stored_status=job.status,
                                     published=[c["text"] for c in result.get("claims", [])],
                                     outcome=job.execution_state.get("objective_outcome", {}).get("outcome"),
                                     website_events=list(web.events)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.app, args.out = args.app.resolve(), args.out.resolve()
    sha = subprocess.check_output(["git", "-C", args.app, "rev-parse", "HEAD"], text=True).strip()
    result = asyncio.run(trace(args))
    with args.out.open("x") as out:
        json.dump(dict(sha=sha, mode="simulated", rows=result), out, indent=2)
    for row in result:
        print(row["case"], row["status"], row.get("decision"), row.get("calls"), row.get("attempts"))
