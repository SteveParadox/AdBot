"""Bind tightened ceilings and usage to the job outside replaceable checkpoints."""

from __future__ import annotations

from math import isfinite
import time

from ...config import settings
from .logic import fingerprint


def _binding(job, task):
    return fingerprint(
        [
            job.id,
            job.owner,
            job.website_id,
            job.snapshot,
            job.started_at,
            job.payload_hash,
            task.objective,
            task.mode,
            task.options,
        ]
    )


def _scope(job, task, envelope):
    return {"scope": _binding(job, task), "limits": envelope}


def _charges(job, task, limits, *, live):
    observed = job.execution_state.get("observed_steps", 0)
    conf = job.snapshot["configuration"]
    if (
        not isinstance(limits, dict)
        or limits.get("tier") != "adaptive"
        or limits.get("version") != 1
        or any(type(limits.get(k)) is not int or limits[k] < 1 for k in ("max_tokens", "max_steps", "max_model_calls"))
        or type(limits.get("deadline")) not in (int, float)
        or not isfinite(limits["deadline"])
        or not job.started_at < limits["deadline"] <= job.started_at + conf["max_duration_seconds"]
        or any(
            type(n) is not int or n < 0
            for n in (task.model_calls, task.prompt_tokens, task.completion_tokens, job.pages_visited, observed)
        )
        or limits["max_steps"] > task.options["max_steps"]
        or limits["max_tokens"] > task.options["max_tokens"]
        or live
        and (limits["max_steps"] > settings().agent_max_steps or limits["max_tokens"] > settings().agent_max_tokens)
        or task.prompt_tokens + task.completion_tokens > limits["max_tokens"]
        or task.model_calls >= limits["max_model_calls"]
        or limits["max_model_calls"] > min(24, limits["max_steps"] + 1)
        or job.pages_visited > conf["max_pages"]
        or observed > limits["max_steps"]
    ):
        raise InterruptedError("Adaptive resources unavailable or inconsistent")


def anchor(job, task, envelope):
    """Only a virgin job can establish a new anchor. Require both copies on resume."""
    recorded = job.execution_state.get("adaptive_limits")
    previous = task.memory.get("adaptive_budget")
    if recorded is None:
        if (
            "adaptive_budget" in task.memory
            or "adaptive_limits" in job.execution_state
            or task.model_calls
            or task.prompt_tokens
            or task.completion_tokens
            or job.pages_visited
            or job.execution_state.get("observed_steps")
            or "execution_route" in task.memory
        ):
            raise InterruptedError("Missing original adaptive budget")
    elif (
        not isinstance(previous, dict)
        or fingerprint(_scope(job, task, previous)) != fingerprint(recorded)
        or any(envelope[name] > previous[name] for name in ("max_tokens", "max_steps", "max_model_calls", "deadline"))
    ):
        raise InterruptedError("Missing or widened adaptive budget")
    _charges(job, task, envelope, live=True)
    job.execution_state = {**job.execution_state, "adaptive_limits": _scope(job, task, dict(envelope))}


def recorded(job, task, *, live):
    limits = task.memory.get("adaptive_budget")
    if fingerprint(_scope(job, task, limits)) != fingerprint(job.execution_state.get("adaptive_limits")):
        raise InterruptedError("Adaptive limits no longer agree")
    _charges(job, task, limits, live=live)
    return limits


def current(job, task, runner):
    limits = recorded(job, task, live=True)
    if (
        fingerprint(limits) != fingerprint(runner.memory.get("adaptive_budget"))
        or limits["deadline"] != runner.deadline
        or fingerprint(runner.options)
        != fingerprint({**task.options, "max_tokens": limits["max_tokens"], "max_steps": limits["max_steps"]})
    ):
        raise InterruptedError("Adaptive authority or resources changed")


def checkpoint(job, task, runner, saved):
    """Reconcile only server-side usage. Reject lost or divergent task scope."""
    from .contract import validate_scope
    from .read_scope import restrictions_retained

    current(job, task, runner)
    restrictions_retained(task.memory, saved)
    for state in (task.memory, saved):
        if validate_scope(state, job, task).identity != runner.evaluator.identity:
            raise ValueError("The checkpoint belongs to a different evaluator")
    result = dict(saved)
    for key in ("model_usage", "model_requests", "provider_failures"):
        result.pop(key, None)
        if key in task.memory:
            result[key] = task.memory[key]
    return result


def research_deadline(runner):
    """Protect time for independent replay even when no model is available."""
    return runner.deadline - min(5.0, runner.cfg["max_duration_seconds"] / 8)


def can_research(runner):
    return time.time() < research_deadline(runner)


def cutoff(runner, deadline):
    end = min(deadline, research_deadline(runner))
    if time.time() >= end:
        raise InterruptedError("Remaining time is reserved for verification")
    return end


async def checked_call(runner, function, *args, **kwargs):
    """Wait outside locks for a monitored job, preserving the original deadline."""
    import asyncio
    from ...concurrency import database_call
    from ..model_accounting import AdmissionPaused

    while True:
        try:
            return await database_call(function, *args, **kwargs)
        except AdmissionPaused as pause:
            remaining = cutoff(runner, runner.deadline) - time.time()
            async with asyncio.timeout(remaining):
                await pause.wait()
