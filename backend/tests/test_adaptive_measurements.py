"""Exact, participant-bound quantities. A scale never identifies what it measures."""

from __future__ import annotations

import pytest

from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.reasoning import resolve, validated
from app.agent.adaptive.requirements import compile_request


def judge(goal, *text):
    spec = compile_request(goal)
    facts = [Passage(text=t, subject="Ash", source=f"https://example.invalid/{i}") for i, t in enumerate(text)]
    result = resolve(spec, "Ash", facts, now=0)
    assert validated(spec, "Ash", facts, result, now=0)
    return result.decision


SIZE = "Find straps that are at least 50 cm long and at most 8 mm thick."


@pytest.mark.parametrize(
    ("claim", "verdict"),
    [
        ("This strap is 1 m long and 0.5 cm thick.", "supported"),
        ("This strap is 50 cm long and 8 mm thick.", "supported"),
        ("This strap is 6 mm thick and 0.6 m long.", "supported"),
        ("This strap is 0.49 m long and 5 mm thick.", "contradicted"),
        ("This strap is 1 m long and 9 mm thick.", "contradicted"),
        ("This strap is 2 m long and 8 mm wide.", "insufficient"),
        ("This strap is 0.4 m deep and 3 mm high.", "insufficient"),
        ("This strap is about 50 cm long and 7 mm thick.", "insufficient"),
        ("This strap is 50 cm long and its liner is 1 mm thick.", "insufficient"),
        ("This strap is 50 cm long and a neighboring strap is 6 mm thick.", "insufficient"),
        ("This strap could be 75 cm long and 1 mm thick.", "insufficient"),
        ("This strap might become 50 cm long and 1 mm thick.", "insufficient"),
        ("This strap is 50 cm long and may be 3 mm thick.", "insufficient"),
        ("This strap has an insert 50 cm long and 3 mm thick.", "insufficient"),
        ("This strap is 50 cm long and 4 mm thick if stretched.", "insufficient"),
        ("This strap is 50 cm long or 4 mm thick.", "insufficient"),
        ("This strap is 1 m long and 8 mg thick.", "insufficient"),
        ("This strap is 1 m long and 8 mm thick on the ends.", "insufficient"),
    ],
)
def test_two_measurements_preserve_property_owner_and_unit(claim, verdict):
    assert judge(SIZE, claim).status == verdict


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        ("The log for the same pack shows 8 plates.", "insufficient"),
        ("The ledger for the same pack lists exactly 10 plates.", "insufficient"),
        ("The log for the same pack shows 5 plates.", "supported"),
        ("The log for a different pack shows 8 plates.", "supported"),
        ("The log for the same pack shows 8 papers.", "supported"),
        ("The same pack has 8 plates.", "conflict"),
    ],
)
def test_opposing_count_with_indirect_attribution_cannot_be_discarded(second, expected):
    result = judge("Find packs with no more than 6 plates.", "This pack has exactly 5 plates.", second)
    assert result.status == expected
    assert len(result.citations) == (1 if expected == "supported" else 2)


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        ("Our case has 6 cables.", "supported"),
        ("This case consists of 6 cables.", "supported"),
        ("This case consists of 7 cables.", "contradicted"),
        ("This case has an adapter for 6 cables.", "insufficient"),
        ("This case has labels on 6 cables.", "insufficient"),
        ("This case has 6 cables per compartment.", "insufficient"),
        ("This case is a kit containing 6 cables.", "insufficient"),
        ("This case has a chart that consists of 6 cables.", "insufficient"),
    ],
)
def test_direct_counts_do_not_bind_an_embedded_subject(text, verdict):
    assert judge("Find cases with exactly 6 cables.", text).status == verdict
