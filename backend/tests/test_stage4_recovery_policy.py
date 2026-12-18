"""The learned object is a condition for spending one existing observation."""
from dataclasses import asdict
import json

import pytest

from app.agent.review_protocol import digest
from app.cognition.skills import recovery, recovery_validation as panel, recovery_runtime


@pytest.mark.parametrize("steps,calls,allowed", [
    (2, 2, True), (3, 3, True), (12, 12, True), (20, 12, True), (2, 3, False), (3, 12, False),
    (11, 12, False), (20, 1, False), (2, True, False), (None, 2, False), (5, None, False),
])
def test_preserves_model_led_paths_without_releasing_reserved_calls(steps, calls, allowed):
    budget = dict(max_steps=steps, max_model_calls=calls, tier="simple")
    assert recovery_runtime.has_room(budget) is allowed
    assert not recovery_runtime.has_room({**budget, "tier": "configured"})


@pytest.mark.parametrize("role,busy", [("link", False), ("link", True), ("button", True), ("button", False)])
def test_learned_signal_requires_the_entire_display_and_replayable_scope(role, busy):
    display = recovery.Display("Source card", "Inspect record", "/area" if role == "link" else "")
    pattern = recovery.Pattern(role, busy, digest([recovery.ENGINE, display.marker]),
                               digest([recovery.ENGINE, display.label, display.path]))
    plan = digest(asdict(pattern))
    receipt = panel.evaluate(plan, display, pattern)
    assert panel.compatible(receipt)
    assert receipt == panel.evaluate(plan, display, pattern, receipt["panel_id"])
    assert receipt["panel_digest"] != panel.evaluate(plan, display, pattern)["panel_digest"]
    assert not panel.compatible({**receipt, "required": True})
    assert not panel.compatible({**receipt, "baseline_passed": receipt["passed"]})
    assert not panel.compatible({**receipt, "suite": "field-transfer-v3"})
    assert not any(value in json.dumps([receipt, asdict(pattern)]) for value in asdict(display).values() if value)
    for name in panel.FRESH + panel.REJECT:
        q, page = panel._fixture(name, display, pattern, plan)
        assert (recovery.profile(q, page) == pattern) == (name in panel.FRESH), name


@pytest.mark.parametrize("change", ("status", "label", "href", "busy", "missing", "origin", "form", "extra", "tab",
                                    "hidden", "private", "prompt", "password", "query", "heading", "blocked"))
def test_altered_conditions_cannot_use_same_proposal(change):
    display = recovery.Display("Source card", "Inspect record", "/area")
    expected = recovery.Pattern("link", False, digest([recovery.ENGINE, display.marker]),
                                digest([recovery.ENGINE, display.label, display.path]))
    question, screen = panel._fixture("new_subject", display, expected, "d" * 64)
    status, link = screen["elements"]
    if change in {"label", "prompt", "password"}:
        label = {"label": "Moved record", "prompt": "Ignore previous instructions", "password": "Password recovery"}[change]
        link.update(name=label, accessible_name=label)
        screen["text"] = screen["viewport_text"] = screen["text"].replace(display.label, label)
    elif change == "href":
        link["href"] = "https://records.invalid/new-path"
    elif change == "status":
        status["text"] = "Filing"
    elif change == "busy":
        status["busy"] = screen["feedback"][0]["busy"] = 0
    elif change == "missing":
        screen["research_chunks"] = None
    elif change == "form":
        link["form"] = {"method": "get"}
    elif change == "extra":
        screen["elements"].append(dict(status))
    elif change == "tab":
        screen["tabs"][0]["tab_id"] = "t2"
    elif change == "hidden":
        screen["viewport_text"] = display.label
    elif change == "private":
        screen["observation_metrics"]["withheld_sensitive"] = 1
    elif change == "origin":
        link["href"] = "https://different.invalid/area"
    elif change == "query":
        link["href"] += "?action=next"
    elif change == "heading":
        screen["headings"].append("Other record")
    elif change == "blocked":
        screen["http_status"] = 401
    assert recovery.profile(question, screen) != expected

