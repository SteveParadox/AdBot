"""Scheduling must preserve evidence, receipts and ceilings under partial budgets."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
import time

import pytest

from app.agent import offline_collection, offline_nli
from app.agent.membership import role_claim


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.setattr(offline_collection, "installed", lambda: True)
    runner = SimpleNamespace(memory={}, deadline=time.time()+30)
    snapshots = []

    async def save(controller):
        snapshots.append(deepcopy(runner.memory))

    runner.checkpoint = save
    cfg = SimpleNamespace(offline_semantics="installed", offline_semantic_max_pairs=36, offline_semantic_seconds=10)
    return runner, cfg, snapshots


def examples(count):
    return [dict(id=i, subject="survey cameras", name="Atlas", description=(
        f"Maps terrain of survey plots with identifier {i}." if i % 2 else f"Measures a room named Gallery {i}."
    )) for i in range(count)]


def readings(monkeypatch, observer):
    def score(model, premise, hypothesis, asset):
        key = (premise, hypothesis, asset)
        if key in model.scores:
            model.usage["cache_hits"] += 1
            return model.scores[key]
        assert model.usage["pairs"] < model.limit
        model.usage["pairs"] += 1
        score = observer(premise)
        model.scores[key] = (0, score, 1-score)
        return model.scores[key]

    monkeypatch.setattr(offline_nli.LocalInference, "score", score)


async def test_low_remaining_budget_defers_unlikely_items_without_conferring_a_verdict(collector, monkeypatch):
    runner, cfg, snapshots = collector
    rows = examples(12)
    cfg.offline_semantic_max_pairs = 12
    order = []

    def review(items, model):
        order.extend(row["id"] for row in items)
        # Observe only the first two candidates at six pairs apiece.
        model.usage["pairs"] += 12
        return [{"id": row["id"], "prediction": "unknown"} for row in items[:2]]

    monkeypatch.setattr(offline_collection, "evaluate", review)
    results = await offline_collection.classify_local(runner, None, rows, cfg)
    assert list(results) == order[:2] == [1, 3]
    assert snapshots[-1]["offline_semantics"]["assessed"] == snapshots[-1]["offline_semantics"]["abstained"] == 2
    assert all("classification" not in row for row in rows)
    assert all(s["offline_semantics"]["pairs"] + s["offline_semantics"]["reserved_pairs"] <= 12 for s in snapshots)


async def test_reusable_role_probes_are_debited_once_and_cannot_produce_a_match(collector, monkeypatch):
    runner, cfg, snapshots = collector
    rows = examples(8)
    seen = []
    readings(monkeypatch, lambda text: .99 if text == rows[4]["description"] else .2)

    def review(items, model):
        for row in items:
            model.score(row["description"], role_claim(row["subject"]), offline_nli.COUNTER)
        seen.extend(row["id"] for row in items)
        return [dict(id=i, prediction="nonmatch") for i in seen]

    monkeypatch.setattr(offline_collection, "evaluate", review)
    results = await offline_collection.classify_local(runner, None, rows, cfg)
    ledger = snapshots[-1]["offline_semantics"]
    assert seen == [4, 1, 3, 5, 7, 0, 2, 6]
    assert results[4]["prediction"] == "nonmatch"
    assert ledger["ranked"] == ledger["cache_hits"] == ledger["pairs"] == 8
    assert ledger["assessed"] == 8 and ledger["reserved_pairs"] == 0
    assert any(s["offline_semantics"]["reserved_pairs"] == 8 for s in snapshots)


async def test_interrupted_review_keeps_the_earlier_observations_and_the_lost_reservation(collector, monkeypatch):
    runner, cfg, snapshots = collector
    cfg.offline_semantic_max_pairs = 100
    rows = examples(16)
    calls = 0

    def review(items, model):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise asyncio.CancelledError
        model.usage["pairs"] += 6 * len(items)
        return [dict(id=row["id"], prediction="match") for row in items]

    def record(decisions):
        runner.memory["observations"] = [d["id"] for d in decisions]

    monkeypatch.setattr(offline_collection, "evaluate", review)
    with pytest.raises(asyncio.CancelledError):
        await offline_collection.classify_local(runner, None, rows, cfg, on_batch=record)
    stored = snapshots[-1]
    assert sorted(stored["observations"]) == list(range(1, 16, 2))
    assert stored["offline_semantics"]["pairs"] == 48
    assert stored["offline_semantics"]["reserved_pairs"] == 52
    runner.memory = stored
    assert await offline_collection.classify_local(runner, None, rows, cfg) == {}
    assert calls == 2


async def test_disabled_mode_spends_no_pairs_and_does_not_read_a_model(collector, monkeypatch):
    runner, cfg, snapshots = collector
    cfg.offline_semantics = "disabled"
    monkeypatch.setattr(offline_collection, "partition", lambda *_: pytest.fail("Unexpected model assessment"))
    assert await offline_collection.classify_local(runner, None, examples(16), cfg) == {}
    assert snapshots == [] and not runner.memory
