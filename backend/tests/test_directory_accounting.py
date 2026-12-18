"""The record storage and local inference receipts must survive interruption."""
from copy import deepcopy
import json
from types import SimpleNamespace
import time

import pytest

from app.agent import offline_collection
from app.agent.directory import DirectoryCollection, directory_result
from app.agent.progress import canonical_url

from test_directory_strategy import Policy, observation, row


def measure(records):
    return len(json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def catalog(state, *, budget=4096, rows=10):
    return DirectoryCollection("semantic:valves", state, objective="List all valves.", max_bytes=budget, max_rows=rows)


def sample(index=0, suffix=0):
    return row(f'Fång "δ" {index}', "Valve", f"https://example.test/{index}/" + "n" * suffix)


@pytest.mark.parametrize("suffix", [0, 400, 960, 1460])
def test_serialize_url_keys_unicode_and_escaped_quotes_before_admitting_rows(suffix):
    state = {}
    directory = catalog(state)
    directory.advance(observation([sample(i, suffix) for i in range(2)], total=2), 1, Policy())
    assert state["record_bytes"] == measure(state["records"]) <= 4096
    result = directory_result(state)
    if suffix >= 960:
        assert len(state["records"]) < 2 and state["resource_limit"]
        assert "budget" in directory.blocker()
        assert not result["verification"]["complete"]


def test_overlong_record_is_not_reintroduced_when_restoring_tighter_limits():
    state = {}
    old = catalog(state, budget=12000)
    old.advance(observation([sample(i, 1190) for i in range(3)], total=3), 1, Policy())
    assert directory_result(state)["verification"]["complete"]
    state["record_bytes"] = 0
    state["classification_calls"] = 4
    first = next(iter(state["records"]))
    restored = catalog(state, rows=2)
    assert state["record_bytes"] == measure(state["records"]) <= restored.max_bytes
    assert state["resource_limit"] and state["classification_calls"] == 4
    assert list(state["records"]) == [first]
    assert not directory_result(state)["verification"]["complete"]
    assert len(directory_result(state)["directory"]["records"]) == 1


def test_conflict_and_replacement_remeasure_each_value_without_refunding_its_key():
    state = {}
    directory = catalog(state)
    page = observation([sample(1), sample(2)], total=2)
    directory.advance(page, 1, Policy())
    page["directory"]["rows"][0]["description"] = "Contradiction"
    directory.advance(page, 2, Policy())
    assert state["records"][canonical_url(sample(1)["href"], record_identity=True)]["classification_conflict"]
    assert state["record_bytes"] == measure(state["records"])


async def test_every_offline_directory_receipt_is_settled_with_the_assessment(monkeypatch):
    def infer(batch, *, model):
        model.usage.update(pairs=2, tokens=25)
        return [dict(id=item["id"], prediction="match", evidence=item["label"]) for item in batch]

    monkeypatch.setattr(offline_collection, "installed", lambda: True)
    monkeypatch.setattr(offline_collection, "evaluate", infer)
    cfg = SimpleNamespace(offline_semantics="installed", offline_semantic_max_pairs=20, offline_semantic_seconds=30)
    saved = []
    memory = {"directory": {}}
    runner = SimpleNamespace(memory=memory, deadline=time.time()+45)

    async def snapshot(controller):
        saved.append(json.loads(json.dumps(runner.memory)))

    runner.checkpoint = snapshot
    directory = catalog(memory["directory"])
    directory.advance(observation([row("Flow", "Pressure regulator")]), 1, Policy())
    await offline_collection.assess_directory(runner, directory, None, cfg)
    assert saved and saved[0]["offline_semantics"]["reserved_pairs"]
    assert saved[-1]["offline_semantics"]["pairs"] == 2
    assert all(cp["directory"].get("offline_semantics") == cp["offline_semantics"] for cp in saved)
    assert saved[-1]["directory"]["record_bytes"] == measure(saved[-1]["directory"]["records"])
    runner.memory = deepcopy(saved[-1])
    # An old checkpoint omitted the public copy even though quota was debited.
    runner.memory["directory"].pop("offline_semantics", None)
    restored = catalog(runner.memory["directory"])
    count = len(saved)
    await offline_collection.assess_directory(runner, restored, None, cfg)
    answer = directory_result(restored.state, restored.blocker())
    assert answer["verification"]["complete"] and len(saved) == count
    assert answer["directory"]["offline_semantics"] == saved[-1]["offline_semantics"]
