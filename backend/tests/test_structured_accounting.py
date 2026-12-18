"""The generating provider and the installed assessor have separate admission gates."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock
import time

import pytest

from app.agent import classification, offline_collection
from app.agent.runner import AgentRunner
from app.agent.structure import READ_STRUCTURE, capture_intact
from app.config import settings
from app.db import AgentTask, transaction
from app.jobs import claim
from test_collection_observation import catalog_page  # noqa: F401
from test_structured_categories import OBJECTIVE, PURPOSE, decision, fallback, finish, optimistic_provider
from test_structured_grounding import capture


@pytest.mark.parametrize("profile", ["disabled", "missing"])
async def test_restored_unresolved_capture_cannot_debit_a_disabled_provider(client, target, monkeypatch, profile):
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider", "local")
    job = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": OBJECTIVE,
                      "memory_enabled": False}).raise_for_status().json()
    # An enabled worker captured the data. The next process restores the
    # snapshot with generation disabled and the earlier charges intact.
    lease = claim()
    previous = AgentRunner(*lease)
    assert previous.id == job["id"]
    previous.enumeration_mode = True
    controller = fallback(descriptions=("No details available.", "Icepack is not a tidal gauge.")).controller
    controller.tabs, controller.active = {}, "t1"
    action = decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "total_quote": "2 items", "fields": [{"name": "Item", "position": 1}],
    })
    previous.capture_records(action, {"url": target["base_url"], "record_groups": [{"id": 1}]}, controller, 1)
    previous.memory["structured_capture"]["classification_calls"] = 1
    previous.memory["enumeration_classification_calls"] = 3
    await previous.checkpoint(controller)
    monkeypatch.setattr(cfg, "ai_provider", "disabled")
    monkeypatch.setattr(cfg, "offline_semantics", "disabled" if profile == "disabled" else "installed")
    monkeypatch.setattr(offline_collection, "installed", lambda: profile != "missing")
    runner = AgentRunner(*lease)
    runner.enumeration_mode = True
    runner.controller = SimpleNamespace(tabs={}, active="t1")
    state = runner.memory["structured_capture"]
    assert capture_intact(OBJECTIVE, state, runner.memory["evidence"])
    for _ in range(2):
        with pytest.raises(ValueError, match="could not be classified"):
            await runner.classify_structured(state)
        await runner.checkpoint(runner.controller)
        with transaction() as session:
            task = session.get(AgentTask, job["id"])
            stored = task.memory["structured_capture"]
            assert stored["classification_calls"] == 1
            assert task.memory["enumeration_classification_calls"] == 3
            assert task.model_calls == task.prompt_tokens == task.completion_tokens == 0
            assert not task.memory.get("model_usage") and not task.memory.get("offline_semantics")
            assert stored["records"]["Channel"]["classification"] == "unknown"
            assert stored["records"]["Icepack"]["classification"] == "excluded"


def install_assessor(monkeypatch, prediction):
    """Simulate only the local scores. Keep worker admission and receipts."""
    monkeypatch.setattr(settings(), "offline_semantics", "installed")
    monkeypatch.setattr(offline_collection, "installed", lambda: True)
    seen = []

    def assess(items, *, model):
        seen.extend(row["name"] for row in items)
        model.usage["pairs"] += len(items)
        return [{"id": row["id"], "prediction": prediction,
                 "evidence": row["description"] if prediction != "unknown" else ""} for row in items]

    monkeypatch.setattr(offline_collection, "evaluate", assess)
    return seen


@pytest.mark.parametrize("exhaustive", [True, False])
async def test_local_abstention_does_not_fall_through_to_generation(monkeypatch, exhaustive):
    monkeypatch.setattr(settings(), "ai_provider", "disabled")
    seen = install_assessor(monkeypatch, "unknown")
    runner = fallback(OBJECTIVE if exhaustive else "List tidal gauges.", enumeration=True)
    runner.deadline = time.time() + 30
    runner.ask_model = AsyncMock(side_effect=AssertionError("Disabled model request"))
    state = runner.memory["structured_capture"]
    if exhaustive:
        with pytest.raises(ValueError, match="could not be classified"):
            await runner.classify_structured(state)
    else:
        await runner.classify_structured(state)
    assert seen == ["Channel", "Icepack"]
    assert all(row["classification"] == "unknown" for row in state["records"].values())
    assert runner.memory["offline_semantics"]["abstained"] == 2
    assert state["classification_calls"] == runner.memory.get("enumeration_classification_calls", 0) == 0
    runner.ask_model.assert_not_awaited()


async def test_aligned_category_offers_only_the_withheld_row_to_installed_review(monkeypatch):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    seen = install_assessor(monkeypatch, "match")
    runner = fallback(labels=("Tidal gauge", "Insulation"))
    runner.deadline = time.time() + 30
    runner.ask_model = AsyncMock(side_effect=optimistic_provider)
    result = await finish(runner)
    assert seen == ["Channel"]
    assert [row["classification_evidence"] for row in result["structured_records"]] == [PURPOSE]
    ledger = runner.memory["offline_semantics"]
    assert ledger["pairs"] == ledger["assessed"] == 1 and not ledger["reserved_pairs"]
    assert runner.memory["structured_capture"]["classification_calls"] == 2
    assert [call.args[0] for call in runner.ask_model.await_args_list] == ["classify", "classify", "verify"]
    for call in runner.ask_model.await_args_list[:2]:
        assert [row["name"] for row in call.args[1]["records"]] == ["Icepack"]


async def test_configured_generation_cannot_opt_in_to_disabled_local_processing(monkeypatch):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    seen = install_assessor(monkeypatch, "match")
    monkeypatch.setattr(settings(), "offline_semantics", "disabled")
    runner = fallback(labels=("Tidal gauge", "Tidal gauge"))
    runner.deadline = time.time() + 30
    runner.ask_model = AsyncMock(side_effect=AssertionError("Unresolved label sent for votes"))
    with pytest.raises(ValueError, match="could not be classified"):
        await finish(runner)
    assert not seen and "offline_semantics" not in runner.memory
    assert runner.memory["structured_capture"]["classification_calls"] == 0


@pytest.mark.parametrize("prediction", ["nonmatch", "unknown"])
async def test_unresolved_label_is_not_sent_for_overriding_votes(monkeypatch, prediction):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    seen = install_assessor(monkeypatch, prediction)
    runner = fallback(labels=("Tidal gauge", "Tidal gauge"))
    runner.deadline = time.time() + 30
    runner.ask_model = AsyncMock(side_effect=AssertionError("Unresolved label sent for votes"))
    saved = {}

    async def checkpoint(_):
        saved.update(deepcopy(runner.memory))

    runner.checkpoint = checkpoint
    for _ in range(2):
        with pytest.raises(ValueError, match="could not be classified"):
            await finish(runner)
        runner.memory = deepcopy(saved)
    expected_batches = 1 if prediction == "nonmatch" else 2
    assert seen == ["Channel", "Icepack"] * expected_batches
    assert runner.memory["offline_semantics"]["pairs"] == 2 * expected_batches
    state = runner.memory["structured_capture"]
    assert state["classification_calls"] == 0
    assert all(row["classification"] == "unknown" for row in state["records"].values())
    assert all("classification_evidence" not in row for row in state["records"].values())


@pytest.mark.parametrize("change", ["description", "label", "step", "source", "objective", "asset", "policy"])
async def test_local_exclusion_veto_is_bound_to_the_same_evidence_and_policy(monkeypatch, change):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    seen = install_assessor(monkeypatch, "nonmatch")
    runner = fallback(labels=("Tidal gauge", "Tidal gauge"))
    runner.deadline = time.time() + 30
    runner.ask_model = AsyncMock(side_effect=AssertionError("Unresolved label sent for votes"))
    state = runner.memory["structured_capture"]
    with pytest.raises(ValueError, match="could not be classified"):
        await runner.classify_structured(state)
    row = state["records"]["Channel"]
    if change in {"description", "label"}:
        other = (fallback(labels=("Tidal gauge", "Tidal gauge"),
                          descriptions=("Records sea level at regular intervals.", "No details available."))
                 if change == "description" else fallback(labels=("Tidal gauges", "Tidal gauge")))
        row.update(other.memory["structured_capture"]["records"]["Channel"])
    elif change == "step":
        row["step_id"] += 1
    elif change == "source":
        row["source_url"] += "/new"
    elif change == "objective":
        runner.objective = "List all tidal gauges."
    elif change == "asset":
        monkeypatch.setattr(offline_collection, "METHOD", "new-installed-revision")
    else:
        monkeypatch.setattr(classification, "REVIEW_POLICY", "new-review-policy")
    seen.clear()
    with pytest.raises(ValueError, match="could not be classified"):
        await runner.classify_structured(state)
    assert seen == (["Channel", "Icepack"] if change in {"objective", "asset", "policy"} else ["Channel"])


@pytest.mark.parametrize("change", ["indirect_subject", "unobserved_label", "unbound_exclusion"])
async def test_ambiguous_veto_never_acquires_a_reusable_key(monkeypatch, change):
    runner = fallback(labels=("Tidal gauge", "Tidal gauge"))
    row = runner.memory["structured_capture"]["records"]["Channel"]
    row["classification"] = "unknown"
    if change == "indirect_subject":
        runner.objective = "Show the selected inventory."
    elif change == "unobserved_label":
        row["observed_excerpts"].remove("Tidal gauge")

    async def local(_runner, _controller, items, _cfg, *, on_batch):
        assert len(items) == 1
        on_batch([{"id": 0, "prediction": "nonmatch",
                   "evidence": "Not in the record" if change == "unbound_exclusion" else PURPOSE}])

    monkeypatch.setattr(offline_collection, "classify_local", local)
    await offline_collection.assess_structured(runner, [row], "semantic:tidal gauge", settings())
    assert row["classification"] == "unknown" and "classification_key" not in row


@pytest.mark.browser
async def test_unresolved_rendered_table_retains_coverage_without_provider(monkeypatch, catalog_page):  # noqa: F811
    monkeypatch.setattr(settings(), "ai_provider", "disabled")
    monkeypatch.setattr(settings(), "offline_semantics", "disabled")
    await catalog_page.set_content(
        "<main><h1>Equipment</h1><p>2 items</p><table>"
        "<thead><tr><th>Item</th><th>Description</th></tr></thead><tbody>"
        "<tr><td>River</td><td>River is a tidal gauge.</td></tr>"
        "<tr><td>Mountain</td><td>No details available.</td></tr></tbody></table></main>"
    )
    groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 300, "rows": 100, "individual": True})
    group = next(row for row in groups if row["kind"] == "row")
    runner = capture([], objective=OBJECTIVE, group=group, enumeration=True)
    runner.ask_model = AsyncMock(side_effect=AssertionError("Disabled model request"))
    with pytest.raises(ValueError, match="could not be classified"):
        await finish(runner)
    state = runner.memory["structured_capture"]
    assert state["expected_count"] == 2 and state["classification_calls"] == 0
    assert {name: row["classification"] for name, row in state["records"].items()} == {
        "River": "match", "Mountain": "unknown",
    }
    assert capture_intact(OBJECTIVE, state, runner.memory["evidence"])
    runner.ask_model.assert_not_awaited()
