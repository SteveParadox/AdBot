"""A classifier cannot recover typed evidence discarded by a former browser observer."""

from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from app.agent.runner import AgentRunner
from app.agent.structure import (SOURCE_GENERATION, capture_digest, capture_intact,
                                 retained_partial, retire_legacy_captures)
from app.config import settings
from app.db import AgentTask, transaction
from app.jobs import claim
from test_structured_categories import OBJECTIVE, URL, decision, fallback, finish


def legacy_checkpoint():
    runner = fallback(header="", descriptions=("This is a tidal gauge.", "This is a tidal gauge."))
    capture = runner.memory["structured_capture"]
    capture.pop("source_generation")
    capture["classification_calls"] = 2
    capture["capture_digest"] = capture_digest(runner.objective, capture, runner.memory["evidence"])
    return runner


async def test_preclassification_capture_cannot_reinterpret_old_tag_text_as_prose():
    runner = legacy_checkpoint()
    runner.ask_model = AsyncMock()
    with pytest.raises(ValueError, match="capture evidence"):
        await finish(runner)
    runner.ask_model.assert_not_awaited()
    capture = runner.memory["structured_capture"]
    capture["source_generation"] = SOURCE_GENERATION
    assert not capture_intact(OBJECTIVE, capture, runner.memory["evidence"])


async def test_resume_retires_obsolete_evidence_and_keeps_budget_and_unrelated_work(client, target, monkeypatch):
    runner = legacy_checkpoint()
    unrelated = {"id": "other", "step_id": 13, "url": URL, "quote": "An independent observation."}
    runner.memory["evidence"].append(unrelated)
    runner.memory.update(enumeration_verified_capture="capture-1", offline_semantics={"pairs": 45},
                         research_partial={"claims": [], "evidence": [unrelated]})
    task = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": OBJECTIVE}).json()
    with transaction() as session:
        saved = session.get(AgentTask, task["id"])
        saved.memory = {**saved.memory, **runner.memory}
    restored = AgentRunner(*claim())
    with transaction() as session:
        durable = session.get(AgentTask, task["id"]).memory
    for memory in (restored.memory, durable):
        assert "structured_capture" not in memory and "enumeration_verified_capture" not in memory
        assert memory["evidence"] == [unrelated]
        assert memory["research_partial"]["evidence"] == [unrelated]
        assert memory["retired_capture_calls"] == 2 and memory["offline_semantics"] == {"pairs": 45}
    restored.memory["planning"] = {}
    restored.controller = fallback().controller
    restored.ask_model = AsyncMock()
    action = decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "total_quote": "2 items", "fields": [{"name": "Item", "position": 1}],
    })
    restored.policy = runner.policy
    restored.capture_records(action, {"url": URL, "record_groups": [{"id": 1}]}, restored.controller, 2)
    capture = restored.memory["structured_capture"]
    assert capture_intact(OBJECTIVE, capture, restored.memory["evidence"])
    monkeypatch.setattr(settings(), "ai_provider", "local")
    monkeypatch.setattr(settings(), "agent_classification_max_calls", 2)
    with pytest.raises(ValueError, match="call budget"):
        await restored.classify_structured(capture)
    restored.ask_model.assert_not_awaited()


def test_legacy_partials_cannot_survive_replay_or_remove_a_shared_current_citation():
    runner = fallback()
    capture = runner.memory["structured_capture"]
    evidence = runner.memory["evidence"]
    partial = {"structured_records": [deepcopy(capture["records"]["Channel"])], "partial": True,
               "evidence": deepcopy(evidence)}
    partial["capture_digest"] = capture_digest(OBJECTIVE, partial, evidence)
    runner.memory["research_partial"] = partial
    assert retained_partial(partial, OBJECTIVE, None, evidence) is None
    assert retire_legacy_captures(OBJECTIVE, runner.memory)
    assert "research_partial" not in runner.memory
    assert runner.memory["evidence"] == evidence and capture_intact(OBJECTIVE, capture, runner.memory["evidence"])
    assert not retire_legacy_captures(OBJECTIVE, runner.memory)


def test_damaged_capture_cannot_masquerade_as_a_valid_legacy_checkpoint():
    runner = legacy_checkpoint()
    runner.memory["evidence"][0]["quote"] = "edited"
    before = deepcopy(runner.memory)
    assert not retire_legacy_captures(OBJECTIVE, runner.memory)
    assert before == runner.memory
