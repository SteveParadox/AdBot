"""Opt-in local resource probe. Run with pytest -q -s tests/hint_dispatch_profile.py."""

import json
import platform
import sqlite3
import time

import httpx
import pytest
import sqlalchemy
from sqlalchemy import event

from app.cognition.memory import service
from app.db import AgentTask, engine, transaction
from test_hint_dispatch import HISTORY, OWNER, Reply, chain, cloud, providers, responses, worker  # noqa: F401


async def test_dispatch_profile(client, target, providers, monkeypatch):  # noqa: F811
    """Measure admission through SQL settlement. Never emit prompts, IDs or keys."""
    site = {key: target[key] for key in ("name", "base_url", "allowed_domains")}
    site.update(authorized=True, configuration={**target["configuration"], "max_duration_seconds": 120})
    assert client.patch("/api/websites/" + target["id"], json=site).status_code == 200
    runner, payload = worker(client, target)
    calls = responses(monkeypatch)
    samples = []
    statements = 0

    def count_sql(*_):
        nonlocal statements
        statements += 1

    def usage():
        with transaction() as session:
            task = session.get(AgentTask, runner.id)
            return (task.model_calls, task.prompt_tokens, task.completion_tokens,
                    (task.memory.get("model_requests") or [{}])[-1])

    # Rotate order to distribute startup and cache effects between arms.
    arms = ("empty", "active", "opt_out")
    for cycle in range(7):
        start = cycle % len(arms)
        for arm in arms[start:] + arms[:start]:
            with transaction() as session:
                service.policy(session, OWNER, lock=True).enabled = arm != "opt_out"
            request = {**payload, "historical_hints": []} if arm == "empty" else payload
            before = usage()
            statements = 0
            events = len(calls)
            event.listen(engine, "before_cursor_execute", count_sql)
            try:
                wall = time.perf_counter_ns()
                cpu = time.process_time_ns()
                result = await runner.ask_model("decide", request, Reply)
                cpu_ms = (time.process_time_ns() - cpu) / 1e6
                wall_ms = (time.perf_counter_ns() - wall) / 1e6
            finally:
                event.remove(engine, "before_cursor_execute", count_sql)
            after = usage()
            assert result.status == "ok" and len(calls) == events + 1
            sent = json.dumps(calls[-1], separators=(",", ":"), ensure_ascii=False)
            assert after[3]["request_chars"] == len(sent)
            if cycle:
                samples.append({
                    "cycle": cycle, "arm": arm, "history_sent": HISTORY in sent,
                    "calls": after[0] - before[0], "request_bytes": len(sent.encode()),
                    "estimated_input": after[3]["estimated_input_tokens"],
                    "mock_input": after[1] - before[1], "mock_output": after[2] - before[2],
                    "sql_statements": statements, "wall_ms": round(wall_ms, 3), "cpu_ms": round(cpu_ms, 3),
                })
    print(json.dumps({
        "probe": "hint_dispatch_v1", "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "httpx": httpx.__version__, "pytest": pytest.__version__, "sqlalchemy": sqlalchemy.__version__,
        "warmup_cycles": 1, "samples": samples,
    }, sort_keys=True))
