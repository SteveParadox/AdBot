"""One API, scheduler tick, queued claim, browser worker and API read. No answers or pages."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def select_fields(row, fields):
    return {field: row[field] for field in fields.split() if field in row}


def delivery(result):
    rows = (result.get("directory") or {}).get("records") or result.get("structured_records") or []
    return dict(
        gaps=(result.get("directory") or {}).get("unknown", 0),
        partial=result.get("partial"), complete=(result.get("verification") or {}).get("complete"),
        claims=[select_fields(c, "text evidence_ids") for c in result.get("claims", [])],
        records=[select_fields(r, "name identity fields id evidence_ids") for r in rows],
        evidence=[select_fields(e, "id step_id url source_url quote record_subject")
                  for e in result.get("evidence", [])],
    )


async def run(request, app_root):
    from lab import admit, application, execute_queued
    limits = request["limits"]
    address = f"http://127.0.0.1:{request['port']}"
    with TemporaryDirectory() as temp:
        env = {"ADBOT_FIXTURE_PORT": str(request["port"]), "ADBOT_ADAPTIVE_INTELLIGENCE": str(request["enabled"])}
        with application(app_root, Path(temp), env=env) as client:
            from app.db import Job, AgentTask, AgentStep, transaction
            from app.scheduler import tick
            from sqlalchemy import select
            objective = request["objective"]
            options = dict(max_steps=limits["max_steps"], max_tokens=limits["max_tokens"])
            if request["enabled"]:
                options["adaptive"] = True
            config = dict(max_duration_seconds=limits["seconds"], max_pages=limits["max_pages"],
                          browser=request["browser"], max_depth=4, retries=2)
            response, preview = admit(client, address, objective, start=request["start"], options=options, config=config)
            data = dict(admission=response.status_code, preview=preview.status_code)
            if response.status_code != 201:
                return data
            identifier = response.json()["id"]
            data["scheduled"] = tick()
            data.update(await execute_queued(identifier, interrupt_after=request["interrupt_after"]))
            public = client.get("/api/agent/tasks/" + identifier).json()
            with transaction() as session:
                job = session.get(Job, identifier)
                task = session.get(AgentTask, identifier)
                steps = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier)
                                        .order_by(AgentStep.number)).all()
                stored = []
                for step in steps:
                    obs = step.observation or {}
                    stored.append(dict(
                        id=step.id, url=obs.get("url"), http=obs.get("http_status"),
                        action=(step.decision or {}).get("decision"), status=step.status,
                    ))
                inventory = (task.memory.get("directory") or {}).get("records", {})
                # Include withheld decisions. Reporting the right positives by accident cannot pass.
                omissions = []
                # Compare cited omission proofs to the host log. Older
                # versions expose only the original per-row source.
                reviews = {r["name"]: r for r in ((public.get("result") or {}).get("directory") or {}).get("reviews", [])
                           if "sources" in r}
                for row in inventory.values():
                    if row.get("classification") != "match":
                        sources = row.get("witnesses") or [
                            dict(step_id=row.get("step_id"), url=row.get("observed_url"), quote=row.get("quote"))
                        ]
                        if row.get("name") in reviews:
                            evidence = reviews[row["name"]]
                            sources = evidence["sources"] if evidence["status"] == row["classification"] else []
                        omissions.append(dict(
                            name=row.get("name"), label=row.get("classification"),
                            proof=[select_fields(src, "step_id url quote record_subject") for src in sources],
                        ))
                data.update(
                    omissions=omissions,
                    # Diagnostic only. Neither the worker's assertions nor
                    # this trace are inputs to the completion grader.
                    findings=[dict(
                        name=row.get("name"), label=row.get("classification"),
                        states=[f["status"] for f in row.get("decision",{}).get("findings",())],
                        reasons=row.get("decision",{}).get("reasons",[]),
                        missing=len(row.get("missing",[])),
                    ) for row in inventory.values()],
                    acquisition_issues=task.memory.get("directory",{}).get("issues",[]),
                    steps=stored, calls=task.model_calls, input_tokens=task.prompt_tokens,
                    output_tokens=task.completion_tokens,
                    unchanged=(
                        public.get("objective") == task.objective == objective
                        and ((public.get("result") or {}).get("directory") or {}).get("reviews")
                        == ((task.result or {}).get("directory") or {}).get("reviews")
                    ),
                    public_status=public.get("status"), stored_status=job.status,
                    outcome=job.execution_state.get("objective_outcome", {}).get("outcome"),
                    result=delivery(public.get("result") or {}), stored=delivery(task.result or {}),
                )
                return data


if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).parent), "/libs"]
    out = os.dup(1)
    os.dup2(2, 1)
    try:
        answer = asyncio.run(run(json.load(sys.stdin), Path(__file__).parent))
    except Exception as exc:
        import traceback
        answer = {"error": type(exc).__name__, "location": [
            [Path(f.filename).name, f.lineno] for f in traceback.extract_tb(exc.__traceback__)[-4:]]}
    with os.fdopen(out, "wb") as dest:
        dest.write(json.dumps(answer, allow_nan=False).encode())
