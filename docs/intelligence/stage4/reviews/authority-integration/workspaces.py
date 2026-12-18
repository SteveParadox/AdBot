"""Two independent synthetic owners, two sites, one in-process application."""
import time

import pytest

from check import record
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import Job, transaction
from app.jobs import acquire, claim
from conftest import OTHER_AUTH
from test_agent import new_task

try:
    from app.agent.model_accounting import HintsRevoked
    from app.cognition.memory.dispatch import HintBinding
    from app.cognition.skills import runtime
    import test_stage4_skill_mapping as mapping
except ImportError:
    mapping = None


API = "/api/memory/v1"
FACT = "Heliotrope Observatory schedules its annual inspection in March."
OTHER = "Heliotrope Observatory schedules its annual inspection in August."
QUESTION = "Find the annual inspection month at Heliotrope Observatory."


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "memory_context_tokens", 2400)
    monkeypatch.setattr(settings(), "ai_provider", "local")


def add(client, text, *, second=False, namespace="workspace"):
    fields = {
        "category": "semantic", "kind": "user", "content": text, "namespace": namespace,
        "provenance": [{"type": "user", "reference": "Operator"}],
    }
    return client.post(API + "/memories", json=fields, headers=OTHER_AUTH if second else None)


def search(client, *, second=False):
    response = client.post(API + "/search", json={"query": QUESTION}, headers=OTHER_AUTH if second else None)
    assert response.status_code == 200
    return {r["id"] for r in response.json()["items"]}


@pytest.mark.parametrize("same", [True, False])
def test_namespaces(client, same):
    first = add(client, FACT).json()["id"]
    second = add(client, FACT if same else OTHER, second=True).json()["id"]
    assert first != second
    checks = {
        "recall": search(client) == {first} and search(client, second=True) == {second},
        "detail": client.get(f"{API}/memories/{first}", headers=OTHER_AUTH).status_code == 404,
        "history": client.get(f"{API}/memories/{second}").status_code == 404,
        "atomic": client.post(API + "/delete", json={"ids": [first, second]}).status_code == 404
                  and search(client) == {first} and search(client, second=True) == {second},
        "erase": client.delete(f"{API}/memories/{first}").status_code == 204 and not search(client),
        "other_still_visible": search(client, second=True) == {second},
        "suppression": add(client, FACT).status_code == 409,
    }
    record(boundary="management", condition="identical" if same else "distinct", checks=checks, passed=all(checks.values()))
    assert all(checks.values())


@pytest.mark.parametrize("condition", ["intact", "own_erase", "other_erase", "workspace_change"])
def test_history(client, target, condition):
    if mapping is None:
        record(boundary="prior_hints", condition=condition, skipped="no_interface")
        pytest.skip("Requires modern binding")
    first = add(client, FACT).json()["id"]
    second = add(client, OTHER, second=True).json()["id"]
    new_task(client, target, QUESTION, memory_enabled=True)
    pair = claim()
    with transaction() as db:
        job = db.get(Job, pair[0])
        assert acquire(db, "execution:" + job.id, pair[1], time.time())
        job.execution_state = {**job.execution_state, "worker_started": True}
    runner = AgentRunner(*pair)
    assert [hint["id"] for hint in runner.hints] == [first]
    binding = HintBinding.capture(runner.hints)
    if condition == "own_erase":
        assert client.delete(f"{API}/memories/{first}").status_code == 204
    elif condition == "other_erase":
        assert client.delete(f"{API}/memories/{second}", headers=OTHER_AUTH).status_code == 204
    elif condition == "workspace_change":
        from check import change
        change(runner, "workspace")
    try:
        runner.account(10, 20, 0, True, {"purpose": "route", "hint_binding": binding})
        accepted = True
    except (HintsRevoked, InterruptedError):
        accepted = False
    correct = accepted == (condition in {"intact", "other_erase"})
    record(boundary="prior_hints", condition=condition, accepted=accepted, passed=correct)
    assert correct


def test_site_bound_skill(client, target):
    if mapping is None:
        record(boundary="skill_owners", condition="second_site", skipped="no_interface")
        pytest.skip("Requires versioned mappings")
    first = target["id"]
    allowed = mapping.active(client, first)
    body = {k: target[k] for k in ("allowed_domains", "configuration")}
    other = client.post("/api/websites", json={
        **body, "name": "Another fixture", "base_url": "http://127.0.0.1:8765/other", "authorized": True,
    })
    assert other.status_code == 201
    second = other.json()["id"]
    observation, groups = mapping.page()
    context = (mapping.GOAL, {}, observation, groups)
    checks = {
        "second_owner_no_discovery": not client.get(mapping.API, headers=OTHER_AUTH).json()["items"],
        "second_owner_no_retirement": mapping.review(client, allowed, action="retire", headers=OTHER_AUTH).status_code == 404,
        "other_site_no_reuse": runtime.propose(mapping.current(second), "active", *context) is None,
        "same_site_reuse": runtime.propose(mapping.current(first), "active", *context) is not None,
    }
    record(boundary="skill_owners", condition="second_site", checks=checks, passed=all(checks.values()))
    assert all(checks.values())
