"""Outcome checks for the isolated local fixtures. Never touches a user job."""


def stored(db, key):
    from app.db import MemoryEntry
    from sqlalchemy import select

    return [
        {"kind": row.kind, "category": row.category, "state": row.state, "content": row.content}
        for row in db.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == key))
    ]


def interrupt(action, runner, result):
    from app.db import AgentTask, Job, ResearchTask, transaction

    assert result["verification"]["complete"] is True
    if action == "changed_answer":
        result["claims"][0]["text"] = "This changed after verification."
    elif action == "changed_citation":
        result["claims"][0][
            "evidence_ids" if getattr(runner, "job_type", "research") == "agent" else "evidence"
        ] = []
    elif action == "changed_evidence":
        result["evidence"][0]["quote"] = "A descriptive passage changed after verification."
    elif action == "cancel":
        with transaction() as db:
            db.get(Job, runner.id).cancel_requested = True
    elif action == "changed_objective":
        with transaction() as db:
            job = db.get(Job, runner.id)
            if job.job_type == "agent":
                db.get(AgentTask, runner.id).objective = "What is the maximum depth of Amber Harbor?"
            else:
                task = db.get(ResearchTask, runner.id)
                task.question = {
                    **task.question,
                    "question": "What is the maximum depth of Amber Harbor?",
                }
    else:
        raise ValueError("Unknown post-verification control")
