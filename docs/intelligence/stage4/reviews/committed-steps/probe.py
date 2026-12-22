"""Count durable source bindings after a forced action-transaction rollback."""

import json
import os

from sqlalchemy import select

from app.agent import runner as runtime
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, Job, AutomationEvent, transaction
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, new_task  # noqa: F401
from test_committed_action import Guide, QUOTE, TARGET


async def test_rollback_binding(client, target, agent_config, monkeypatch):  # noqa: F811
    task = new_task(
        client,
        target,
        "Visit Birch Basin. What is the area?",
        mode="autonomous",
        memory_enabled=False,
        max_steps=4,
    )
    guide = Guide()
    emit = runtime.emit

    def rollback(session, job_id, kind, *args, **kwargs):
        if kind == "agent_action_completed":
            session.flush()
            raise ValueError("Synthetic rollback")
        return emit(session, job_id, kind, *args, **kwargs)

    async def run(runner):
        async def permit(url):
            return runner.policy.check(url)

        runner.permitted = permit
        runner.research_mode = True
        await runner.execute_routed_steps(
            guide, select_route(runner.objective, runner.options), True
        )

    monkeypatch.setattr(agent_config, "agent_max_retries", 1)
    monkeypatch.setattr(runtime, "emit", rollback)
    monkeypatch.setattr(AgentRunner, "run", run)
    await execute(*claim())
    with transaction() as session:
        job = session.get(Job, task["id"])
        saved = session.get(AgentTask, job.id)
        (step,) = session.scalars(select(AgentStep).where(AgentStep.job_id == job.id))
        events = list(
            session.scalars(
                select(AutomationEvent.event_type).where(
                    AutomationEvent.job_id == job.id
                )
            )
        )
        sources = [
            row
            for row in saved.memory["evidence"]
            if row["step_id"] == step.id and row["quote"] == QUOTE
        ]
        report = dict(
            job=job.status,
            step=step.status,
            dispatches=guide.dispatched.count(TARGET),
            completed=events.count("agent_action_completed"),
            goal=events.count("goal_verified"),
            bound_in_working_memory=len(sources),
            bound_in_durable_observation=QUOTE
            in json.dumps([step.observation, step.outcome.get("evidence_observation")]),
            recent=[r["action"] for r in saved.memory["recent_actions"]],
        )
        with open(os.environ["OUT"], "x") as output:
            print(json.dumps(report, indent=2), file=output)
        assert report["job"] == report["step"] == "failed"
        assert report["dispatches"] == 1 and report["completed"] == report["goal"] == 0
        assert not sources or report["bound_in_durable_observation"]
