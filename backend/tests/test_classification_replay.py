"""Replay two isolated, blind assessments captured outside the provider stack.

The two reviewers received only their respective production payloads. Each
returned one label per ID and cited excerpt 1 (0 for unknown). The second
reviewer's records arrived in reverse ID order. This tests the acceptance
policy with fixed answers. Neither a model endpoint nor weights are required.
"""
from inspect import signature

import pytest

from app.agent.classification import AssessmentBatch, apply_assessments, assessment_payload
from app.agent.routing import directory_intent

CATALOG = [
    ("Oak", "Times the rotation of three exposed cups to report how fast the air is moving."),
    ("Ash", "Logs the angle of a roof or hillside relative to a horizontal plane in degrees."),
    ("Alder", "Sends laser pulses into the sky and reports the height of the lowest cloud layer."),
    ("Pine", "Holds an anemometer steady on a railing during use and protects it during travel."),
    ("Palm", "The next edition will be announced in September."),
    ("Birch", "Calculates the slope of a tunnel by sensing its tilt relative to gravity."),
]
LABELS = {"M": "match", "E": "excluded", "U": "unknown"}


def response(labels, order):
    return AssessmentBatch(records=[
        {"id": index, "classification": LABELS[label], "evidence": int(label != "U")}
        for index, label in zip(order, labels, strict=True)
    ])


@pytest.mark.parametrize("subject,first,second,expected", [
    ("clinometers", "EMEEUM", "MUEEME", {"Ash", "Birch"}),
    ("anemometers", "MEEEUE", "EUEEEM", {"Oak"}),
    ("ceilometers", "EEMEUE", "EUEMEE", {"Alder"}),
])
def test_replay_objective_switch(subject, first, second, expected):
    objective = f"List all {subject}."
    entity = directory_intent(objective, {}) or "semantic:" + subject
    rows = [dict(name=n, category="", description=q, quote=q, classification="unknown") for n, q in CATALOG]
    paired = "review" in signature(apply_assessments).parameters
    payload = assessment_payload(entity, rows, expanded=True, **({"objective": objective} if paired else {}))
    review = {"review": response(second, range(6, 0, -1))} if paired else {}
    apply_assessments(rows, payload, response(first, range(1, 7)), **review)
    assert {row["name"] for row in rows if row["classification"] == "match"} == expected
    assert {row["name"] for row in rows if row["classification"] == "unknown"} == {"Palm"}
    assert all(row["classification_quote"] == row["quote"] for row in rows if row["classification"] != "unknown")
