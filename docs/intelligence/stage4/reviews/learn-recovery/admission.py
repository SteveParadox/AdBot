"""Validate a passive read after an actual, pre-dispatch token refusal.

Use temporary Python objects and SAVEPOINTs in the in-process HTTP review.
No intentionally changed state reaches the actual browser action.
"""
from contextlib import ExitStack
from dataclasses import replace
import hashlib
from pathlib import Path
from unittest.mock import patch

import probe
import wire


async def run(client, emit, baseline):
    from app.cognition.skills.recovery_runtime import Selection
    from app.config import settings
    from app.db import AgentTask
    emit(dict(admission_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    original = Selection.recheck

    def replay(selection, session, job, runner, decision, observation):
        kind = "native" if settings().ai_ollama_native else "compatible"
        assert selection.trigger == "tokens" and selection.denied_tokens > 0
        task = session.get(AgentTask, job.id)
        totals = runner.model.usage_totals
        identity = runner.model.usage_id
        assert runner.memory["model_usage"] == {identity: totals} and not any(totals.values())
        absent = {k: v for k, v in runner.memory.items() if k != "model_usage"}
        for check, allowance, updated, counters, client_totals in (
            ("valid", selection.denied_tokens, runner.memory, {}, totals),
            ("lower allowance", selection.denied_tokens - 1, runner.memory, {}, totals),
            ("swapped trigger", None, runner.memory, {}, totals),
            ("missing runner snapshot", selection.denied_tokens, absent, {}, totals),
            ("empty runner snapshot", selection.denied_tokens, {**absent, "model_usage": {}}, {}, totals),
            ("changed client", selection.denied_tokens, {**absent, "model_usage": {"other": totals}}, {}, totals),
            ("changed counter", selection.denied_tokens, runner.memory, {}, {**totals, "reported_input": 1}),
            ("lost snapshot and changed counter", selection.denied_tokens, absent, {}, {**totals, "reported_input": 1}),
            ("durable request", selection.denied_tokens, runner.memory, {"model_calls": 1}, totals),
            ("durable charge", selection.denied_tokens, runner.memory, {"prompt_tokens": 1}, totals),
            ("durable latency", selection.denied_tokens, runner.memory, {"model_latency_ms": 1}, totals),
            ("prior usage", selection.denied_tokens, runner.memory,
             {"memory": {**task.memory, "model_usage": {identity: totals}}}, totals),
        ):
            with ExitStack() as stack:
                save = session.begin_nested()
                stack.callback(save.rollback)
                stack.enter_context(patch.object(runner, "memory", updated))
                stack.enter_context(patch.object(runner.model, "usage_totals", client_totals))
                for field, value in counters.items():
                    setattr(task, field, value)
                session.flush()
                accepted = original(replace(selection, denied_tokens=allowance),
                                    session, job, runner, decision, observation)
                emit(dict(boundary="token_handoff", arm=kind, check=check, accepted=accepted))
        return original(selection, session, job, runner, decision, observation)

    with patch.object(Selection, "recheck", replay):
        await wire.run(client, emit, baseline, budgets=(5300,))


if __name__ == "__main__":
    probe.run = run
    probe.main()
