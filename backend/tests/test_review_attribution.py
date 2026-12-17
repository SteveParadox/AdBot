"""Uncited contrary observations survive the proposer's paraphrase."""
from types import SimpleNamespace

import pytest

from app.agent.claim_review import review
from app.agent.contracts import Claim, Verification


@pytest.mark.parametrize("other, expected", [
    ("Birch costs €47.", True),
    ("Birch costs €39.", False),
    ("Slate costs €47.", False),
    ("Birch cost €47 in 2024.", False),
])
async def test_check_actual_measurement_behind_reworded_claim(other, expected):
    runner = SimpleNamespace(memory={}, research_mode=True)
    evidence = {"a": {"quote": "Birch costs €39."}, "b": {"quote": other}}
    claim = Claim(text="Birch is priced at €39.", evidence_ids=["a"])
    criterion = "Claim 1: " + claim.text
    verification = Verification(complete=True, explanation="Accepted", checks=[
        {"criterion": criterion, "met": True, "evidence_ids": ["a"]}])
    findings = await review(runner, [claim], verification, {criterion}, evidence)
    assert bool(findings) == expected
    if expected:
        assert runner.memory["claim_review"]["disputed"]
        assert not verification.checks[0].met
