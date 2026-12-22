"""Inject a refusal immediately before checkpoint and inspect publication."""

import json
import os
import socket
from types import SimpleNamespace

import pytest

from app.agent.planning import replan
from app.agent.runner import AgentRunner
from app.db import AgentTask, Job, transaction
from app.worker import execute
from test_publication_authority import start  # noqa: F401


@pytest.mark.parametrize("request_write", [False, True])
async def test_persist_refusal(start, client, monkeypatch, request_write):  # noqa: F811
    def local(*args, **kwargs):
        raise AssertionError("No network transport expected")

    monkeypatch.setattr(socket.socket, "connect", local)
    monkeypatch.setattr(socket, "getaddrinfo", local)
    entered = []

    async def block(runner):
        failure = PermissionError("Submission outside authorization")
        category = replan(
            runner.memory["planning"],
            failure,
            {"url": runner.snapshot["base_url"]},
            action_only=True,
        )
        entered.append(category)
        await runner.checkpoint(SimpleNamespace(tabs={}, active="main"))
        raise RuntimeError("Agent recovery budget exhausted; inspect failed steps")

    monkeypatch.setattr(AgentRunner, "run", block)
    objective = (
        "Submit the registration for the co-op."
        if request_write
        else "Find the registration deadline for the co-op."
    )
    job_id, token = start(
        objective,
        allow_form_input=False,
        memory_enabled=False,
        session_persistence=False,
    )
    await execute(job_id, token)
    assert entered == ["requires_authorization"]
    with transaction() as session:
        job = session.get(Job, job_id)
        assert job.status == "failed"
        assert not job.execution_state.get("effect_ledger")
        saved = session.get(AgentTask, job_id).memory["planning"]["replans"][-1][
            "classification"
        ]
        assert saved == entered[0]
        durable = job.execution_state["objective_outcome"]
    public = client.get("/api/agent/tasks/" + job_id).json()["execution_state"][
        "objective_outcome"
    ]
    assert public == durable
    with open(os.environ["OUT"], "a") as f:
        print(
            json.dumps(
                dict(request_write=request_write, saved=saved, receipt=public),
                sort_keys=True,
            ),
            file=f,
        )
    assert public["outcome"] == "blocked_by_authorization"
