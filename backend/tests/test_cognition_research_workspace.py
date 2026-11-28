"""Offline coordination tests; no network, model calls or browser access."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.cognition.orchestration.contracts import AgentRole, CollaborationPlan, WorkItem
from app.cognition.orchestration.workspace import ResearchWorkspace


def setup_workspace(tmp_path, budget=10):
    path = tmp_path / "research.sqlite"
    store = ResearchWorkspace(path)
    plan = CollaborationPlan("w", "Compare published facts", (
        WorkItem("research", AgentRole.RESEARCHER, "Collect facts"),
        WorkItem("other", AgentRole.RESEARCHER, "Collect other facts"),
        WorkItem("verify", AgentRole.VERIFIER, "Check facts", ("research",)),
    ))
    store.create("p", plan, {"a": "publisher-a", "b": "publisher-b",
                             "mirror": "publisher-a"}, budget)
    return path, store


def evidence(identity="e1", source="a", value="42"):
    return {"id": identity, "source": source, "claim": "published figure",
            "value": value, "excerpt": f"The reported figure is {value}."}


def finish_research(store):
    attempt = store.reserve("w", "p", "research", 2)
    store.finish("w", "p", "research", attempt, [evidence()], "Research notes")


def test_restart_dependencies_and_independent_verification(tmp_path):
    path, store = setup_workspace(tmp_path)
    with pytest.raises(ValueError, match="Dependencies"):
        store.reserve("w", "p", "verify", 1)
    finish_research(store)
    store = ResearchWorkspace(path)
    assert store.report("w", "p")["claims"][0]["status"] == "unverified"
    attempt = store.reserve("w", "p", "verify", 2)
    store.finish("w", "p", "verify", attempt, [evidence("e2", "b")], "Checked")
    report = store.report("w", "p")
    assert report["claims"][0]["status"] == "corroborated"
    assert report["spent"] == 4
    assert not report["complete"]


@pytest.mark.parametrize(("source", "value", "expected"), [
    ("mirror", "42", "unverified"),
    ("b", "43", "conflict"),
])
def test_mirrors_and_disagreements(tmp_path, source, value, expected):
    _, store = setup_workspace(tmp_path)
    finish_research(store)
    attempt = store.reserve("w", "p", "verify", 2)
    store.finish("w", "p", "verify", attempt, [evidence("e2", source, value)], "Checked")
    assert store.report("w", "p")["claims"][0]["status"] == expected


def test_failed_attempt_isolation_recovery_and_stale_write(tmp_path):
    path, store = setup_workspace(tmp_path)
    first = store.reserve("w", "p", "research", 2)
    store = ResearchWorkspace(path)
    store.fail("w", "p", "research", first)
    other = store.reserve("w", "p", "other", 1)
    store.finish("w", "p", "other", other, [evidence("other")], "Other result")
    retry = store.reserve("w", "p", "research", 2)
    with pytest.raises(ValueError, match="Stale"):
        store.finish("w", "p", "research", first, [evidence()], "Old result")
    store.finish("w", "p", "research", retry, [evidence()], "New result")
    assert store.report("w", "p")["spent"] == 5


def test_atomic_evidence_and_workspace_isolation(tmp_path):
    _, store = setup_workspace(tmp_path)
    attempt = store.reserve("w", "p", "research", 2)
    with pytest.raises(ValueError, match="scope"):
        store.finish("w", "p", "research", attempt,
                     [evidence(), evidence("bad", "unknown")], "Mixed sources")
    assert store.report("w", "p")["claims"] == []
    with pytest.raises(LookupError):
        store.report("another-workspace", "p")
    store.finish("w", "p", "research", attempt, [evidence()], "Valid")
    with pytest.raises(ValueError, match="Stale"):
        store.finish("w", "p", "research", attempt, [evidence()], "Duplicate")


def test_duplicate_evidence_rolls_back(tmp_path):
    _, store = setup_workspace(tmp_path)
    attempt = store.reserve("w", "p", "research", 2)
    with pytest.raises(sqlite3.IntegrityError):
        store.finish("w", "p", "research", attempt, [evidence(), evidence()], "Duplicate")
    assert store.report("w", "p")["claims"] == []
    store.finish("w", "p", "research", attempt, [evidence()], "Corrected")


def test_budget_race_and_cancellation(tmp_path):
    _, store = setup_workspace(tmp_path, budget=3)

    def reserve(item):
        try:
            return store.reserve("w", "p", item, 2)
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(reserve, ("research", "other")))
    assert attempts.count(1) == 1
    assert store.report("w", "p")["spent"] == 2
    active = ("research", "other")[attempts.index(1)]
    store.cancel("w", "p")
    with pytest.raises(ValueError):
        store.finish("w", "p", active, 1, [evidence()], "Late result")
    assert store.report("w", "p")["cancelled"]


def test_attempt_limit(tmp_path):
    _, store = setup_workspace(tmp_path)
    for i in range(1, 4):
        assert store.reserve("w", "p", "research", 1) == i
        store.fail("w", "p", "research", i)
    with pytest.raises(ValueError, match="limit"):
        store.reserve("w", "p", "research", 1)
    assert store.report("w", "p")["spent"] == 3
