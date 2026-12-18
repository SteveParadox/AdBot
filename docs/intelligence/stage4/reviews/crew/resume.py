"""Compare fresh and recovered reviews across two revisions in an ephemeral SQLite installation."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


def child(phase, root):
    app_root = Path.cwd()
    sys.path[:0] = [str(app_root / "backend"), str(app_root / "scripts")]
    from benchmark_stage4_coordination import check, prepare, start

    engine = start(root)
    try:
        from sqlalchemy import select
        from app.agent.contracts import Claim
        from app.agent.coordination import VERSION
        from app.agent.runner import AgentRunner
        from app.config import settings
        from app.db import Job, transaction
        from app.jobs import claim, recover_expired

        settings().agent_parallel_review = True
        quotes = ("Tern saves €75.", "Haven costs €60.", "Bonus copies are available.")
        if phase == "resume":
            with transaction() as session:
                active = session.scalar(select(Job).where(Job.status == "running"))
                active.lease_until = 0
            recover_expired()
            runner = AgentRunner(*claim())
            runner.research_mode = True
            evidence = {str(i): {"id": str(i), "step_id": i, "url": f"https://example.invalid/{i}",
                                 "quote": q} for i, q in enumerate(quotes, 1)}
            runner.memory["evidence"] = list(evidence.values())
        else:
            runner, _, evidence = prepare(("price", None, (), quotes))
        proposal = Claim(text="Tern costs €15 more than Haven.", evidence_ids=["1", "2"])
        issues = asyncio.run(check((runner, [proposal], evidence)))
        receipt = runner.memory["claim_review"]
        print(json.dumps({"phase": phase, "version": VERSION, "accepted": not issues, "feedback": issues,
                          "reused": receipt["reused"], "units": receipt["used"]}))
    finally:
        engine.dispose()


def snapshot(revision, path):
    full = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"],
                                   text=True).strip()
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "archive", full, "backend", "scripts/benchmark_stage4_coordination.py"],
                       stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as source:
            source.extractall(path, filter="data")
    return full


def main(previous, updated):
    with tempfile.TemporaryDirectory(prefix="review-resume-") as dirname:
        root = Path(dirname)
        old, new = root / "prior", root / "candidate"
        before, after = snapshot(previous, old), snapshot(updated, new)
        outcomes = {}
        for phase, cwd in (("prior", old), ("resume", new), ("clean", new)):
            result = subprocess.check_output([sys.executable, "-I", str(Path(__file__).resolve()), "--child",
                                              phase, str(root)], cwd=cwd, text=True)
            outcomes[phase] = json.loads(result)
        consistent = outcomes["resume"]["accepted"] == outcomes["clean"]["accepted"]
        print(json.dumps({"before": before, "after": after, "consistent": consistent, **outcomes}, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--child":
        child(*sys.argv[2:])
    else:
        main(*sys.argv[1:])
