"""Rejected or unbound observations must stay unverified across recovery."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.agent.contracts import Verification
from app.agent.partial_review import retain_progress, withhold_unbound


QUESTION = "What is the width of Broome Street?"
TARGET = "Broome Street has a width of 10 metres."
CONTEXT = "Broome Street is paved."
LABEL = "Claim 1: " + TARGET
SECOND = "Claim 2: " + CONTEXT
CHECKS = {LABEL: {"a"}, SECOND: {"b"}}


def state():
    return {"evidence": [{"id": "a", "quote": TARGET}, {"id": "b", "quote": CONTEXT}]}


def retain(memory, *checks, broad=False):
    rows = [{"criterion": QUESTION, "met": True, "evidence_ids": ["a", "b"]}]
    rows.extend({"criterion": key, "met": met, "evidence_ids": ids} for key, met, ids in checks)
    verdict = Verification(complete=False, explanation="Independent coverage incomplete.", checks=rows)
    retain_progress(memory, verdict, [QUESTION], {"a", "b"}, None if broad else CHECKS,
                    lambda check, ids: "a" in check.evidence_ids)
    partial = memory.get("research_partial", {})
    criteria = partial.get("verification", {}).get("supported_criteria", {})
    assert not partial.get("verification", {}).get("complete")
    return [claim["text"] for claim in partial.get("claims", [])], set(criteria.get(QUESTION, []))


@pytest.mark.parametrize("votes", [
    [], [(LABEL, False, ["a"])], [(LABEL, True, ["b"])],
    [(LABEL, True, ["a"]), (LABEL, True, ["a"])],
    [(LABEL, True, ["a", "missing"])],
])
def test_negative_specific_review_survives_missing_or_broad_positive_votes(votes):
    memory = state()
    assert retain(memory, (LABEL, True, ["a"]), (SECOND, True, ["b"])) == ([TARGET, CONTEXT], {"a", "b"})
    assert retain(memory, *votes, (SECOND, True, ["b"])) == ([CONTEXT], set())
    restored = deepcopy(memory)
    assert retain(restored, broad=True) == ([CONTEXT], set())
    assert retain(restored, (LABEL, True, ["a"]), (SECOND, False, ["b"])) == ([TARGET], {"a"})


def test_invalid_reference_does_not_become_a_verified_excerpt_on_an_objective_only_retry():
    memory = state()
    invalid = SimpleNamespace(text=TARGET, evidence_ids=["invented"])
    withhold_unbound(memory, [invalid], {row["id"]: row for row in memory["evidence"]})
    assert memory["withheld_research_evidence"] == ["a"]
    assert retain(deepcopy(memory), broad=True) == ([], set())


def test_unverified_fallback_cannot_be_promoted_solely_because_it_was_retained_before():
    memory = state()
    memory["research_partial"] = {"partial": True, "claims": [], "evidence": memory["evidence"]}
    assert retain(memory, (SECOND, True, ["b"])) == ([CONTEXT], set())
