"""Capability timing must be grounded in the current observed offering."""
import pytest

from app.agent.classification import grounded_assessment
from app.agent.membership import evaluate
from app.agent.membership_signals import read


@pytest.mark.parametrize("condition", [
    "if the proposed expansion is approved",
    "if the conversion is completed",
    "upon approval of a separate permit",
    "once the planned upgrade is installed",
    "provided that funding is secured",
    "after the new system is commissioned",
    "subject to a future modification",
])
def test_unestablished_prerequisites_cannot_prove_a_functional_equivalent(condition):
    statement = "Converts printed material to digital images " + condition + "."
    item = {"name": "Arbor", "description": statement, "quote": statement,
            "subject": "document scanners", "category": ""}
    decision, = evaluate([item], model=object())
    assert (decision["prediction"], decision["evidence"]) == ("unknown", "")
    for answer in ("match", "excluded"):
        assert not grounded_assessment(answer, statement, item, "semantic:" + item["subject"])


@pytest.mark.parametrize("operation", [
    "Warns if a motor exceeds its recommended rotation speed.",
    "Sounds an alarm once the fluid drains below the safety line.",
    "Shows a warning when a request is refused.",
    "Shuts off the line if a leak is detected.",
])
def test_an_operating_trigger_does_not_make_a_current_function_hypothetical(operation):
    assert not read({"description": operation}, "safety devices").needs_detail
