"""Trace a host-rejected teaching example separately, without changing its grade."""

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from report import BASELINE, CANDIDATE, PANEL_SHA, load_panel


async def trace(client):
    from app.agent.claim_review import publishable
    from app.db import AgentStep, AgentTask, Job, Session
    from field_transfer_probe import references
    from recovery_transfer_probe import attempt, loopback, register
    from sqlalchemy import select

    cohort = load_panel()[1]
    teacher = cohort["teachers"][0]
    objective = f"What is the {teacher['field'].lower()} of {teacher['subject']}?"
    exact = teacher["field"] + ": " + teacher["value"]
    async with loopback() as web:
        site = register(client, web)
        row = await attempt(client, web, site, cohort, teacher, "teacher-0")
        detail = {"base_url": site["base_url"] + "/detail"}
        with Session() as session:
            job = session.scalars(select(Job)).one()
            task = session.get(AgentTask, job.id)
            steps = session.scalars(
                select(AgentStep).where(AgentStep.job_id == job.id).order_by(AgentStep.number)
            ).all()
            result = task.result or {}
            paths = [
                urlsplit(e.get("url") or "").path
                for e in result.get("evidence", [])
                if e.get("quote") == exact
            ]
            assert set(paths).issubset({"/reference", "/reference/detail"})
            observed = steps[-1].observation
            return dict(
                row=row,
                loads=web["loads"],
                exact=exact,
                matched_paths=paths,
                title_matches=observed.get("title") == teacher["subject"],
                exact_observed=exact in observed["text"].splitlines(),
                expected_reference_checks=references(result, objective, exact, site, steps[0].id),
                detail_reference_checks=references(result, objective, exact, detail, steps[0].id),
                verified_outcome=job.execution_state.get("objective_outcome", {}).get("outcome")
                == "verified_complete",
                receipt=publishable(result, task.memory, require_receipt=True),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    tree = args.tree.resolve()
    destination = args.out.resolve()
    sys.path.insert(0, str(tree / "scripts"))
    from benchmark_stage4_memory import configure

    with tempfile.TemporaryDirectory(prefix="teaching-trace-") as folder:
        env = configure(tree, Path(folder))
        assert env["commit"] in {BASELINE, CANDIDATE}
        env.update(models="simulated", real_calls=0, paid_calls=0, browser="Chromium over loopback HTTP")
        sys.path.insert(0, str(tree / "backend" / "tests"))
        from app.main import app
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
            log = asyncio.run(trace(client))
    log.update(panel_sha256=PANEL_SHA, environment=env)
    with destination.open("x") as f:
        f.write(json.dumps(log, indent=2) + "\n")


if __name__ == "__main__":
    main()
