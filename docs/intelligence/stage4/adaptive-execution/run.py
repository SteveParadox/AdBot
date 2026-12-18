"""Measure the public discovery controls in a temporary export of one revision."""
import argparse
import asyncio
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit


def audit(case):
    """Collect just the locally created fields needed for a separate grade."""
    from sqlalchemy import select
    from app.db import AgentStep, AgentTask, Job, Website, transaction

    with transaction() as session:
        job = session.scalar(select(Job).order_by(Job.created_at.desc()).limit(1))
        task = session.get(AgentTask, job.id)
        if task.objective != case.objective:
            raise ValueError("Expected exactly one active case")
        root = session.get(Website, job.website_id).base_url
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id)
                                .order_by(AgentStep.number)).all()

        def source(page):
            url = page.get("url", "")
            if url and not url.startswith(root):
                raise ValueError("Non-fixture origin")
            return {"path": urlsplit(url).path, "status": page.get("http_status"),
                    "quotes": [r["quote"] for r in page.get("research_chunks", ())]}

        result = task.result or {}
        step_numbers = {step.id: step.number for step in steps}
        refs = [{"id": row["id"], "quote": row["quote"], "path": source(row)["path"],
                 "status": row.get("verification_status"), "step": step_numbers.get(row["step_id"])}
                for row in result.get("evidence", ())]
        return {"objective": task.objective, "claims": result.get("claims", []), "evidence": refs,
                "checks": result.get("verification", {}).get("checks", []),
                "observations": [{"step": step.number, "before": source(step.observation),
                                  "after": source(step.outcome.get("evidence_observation", {})),
                                  "recovery": step.outcome.get("read_recovery")} for step in steps]}


def export(revision, target):
    with tempfile.TemporaryFile() as buf:
        subprocess.run(["git", "archive", revision, "backend", "scripts/benchmark_stage4_coordination.py"],
                       check=True, stdout=buf)
        buf.seek(0)
        with tarfile.open(fileobj=buf) as archive:
            archive.extractall(target, filter="data")


def run():
    cli = argparse.ArgumentParser()
    cli.add_argument("revision")
    cli.add_argument("output", type=Path)
    cli.add_argument("--cases", nargs="+")
    args = cli.parse_args()
    probe = Path(__file__).resolve().parents[4] / "backend/tests"
    revision = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options",
                                        args.revision + "^{commit}"], text=True).strip()
    with tempfile.TemporaryDirectory(prefix="adaptive-") as root:
        tree = Path(root) / "checkout"
        export(revision, tree)
        sys.path[:0] = [str(tree / "backend"), str(probe), str(tree / "scripts")]
        from benchmark_stage4_coordination import start

        engine = start(root)
        try:
            from fastapi.testclient import TestClient
            from app.main import app
            from adaptive_probe import CASES, exercise

            with TestClient(app) as client, args.output.open("x", encoding="utf8") as out:
                client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
                for case in CASES:
                    if args.cases and case.name not in args.cases:
                        continue
                    row = asyncio.run(exercise(client, case))
                    row.update(revision=revision, fixture=hashlib.sha256((probe / "adaptive_probe.py").read_bytes()).hexdigest(),
                               python=platform.python_version(), playwright=version("playwright"), audit=audit(case),
                               process_peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
                    print(json.dumps(row), file=out, flush=True)
                    print(case.name, row["status"], row["verified"], row["loads"], row["calls"], flush=True)
        finally:
            engine.dispose()


if __name__ == "__main__":
    run()
