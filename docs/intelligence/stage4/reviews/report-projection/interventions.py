"""Partial-publication interventions for the supplementary review adapter."""
from copy import deepcopy


def additional(job_id, event, controls):
    if not event:
        return []
    from sqlalchemy import select

    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, transaction

    triggered = []
    original = AgentRunner.run

    async def observe(runner):
        try:
            return await original(runner)
        finally:
            with transaction() as session:
                step = next(s for s in session.scalars(select(AgentStep).where(AgentStep.job_id == job_id))
                            if s.decision.get("decision") == "CAPTURE_RECORDS")
                task = session.get(AgentTask, job_id)
                memory = deepcopy(task.memory)
                saved = memory["research_partial"]
                assert not triggered and len(saved["structured_records"]) == 1 and saved["partial"] is True
                triggered.append(dict(stage="partial", step=step.id, prior=step.status))
                if event == "failed_step":
                    step.status = "failed"
                elif event == "edited_selection":
                    saved["structured_records"][0]["fields"]["Material"] = "Unobserved"
                elif event == "edited_quote":
                    saved["evidence"][0]["quote"] = "Unobserved"
                elif event == "edited_draft":
                    saved["report"]["drafts"] = [dict(identity="Other", status="draft", body="Unobserved")]
                elif event == "missing_capture":
                    memory.pop("report_capture")
                else:
                    raise AssertionError("Unknown review condition")
                task.memory = memory

    controls.setattr(AgentRunner, "run", observe)
    return triggered
