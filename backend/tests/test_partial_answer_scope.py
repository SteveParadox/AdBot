"""Only responsive excerpts may be called claims, including after restore."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.agent.contracts import Verification
from app.agent import partial_review


QUESTION = "What is the price of Rowan Air?"
VALUE = "Rowan Air costs €48."
WRONG = "Rowan Air Ultra costs €91. This is the current catalogue."
INTEREST = "What is the height of Somnia? What is the width of Brava?"


def state(question, *quotes):
    return {
        "planning": {"specification": {"objective": question, "success_criteria": [question]}},
        "evidence": [{"id": str(index), "quote": text, "url": "https://example.org/"}
                     for index, text in enumerate(quotes)],
    }


def optimistic(memory, question, *keys):
    labels = {f"Claim {n}: {memory['evidence'][int(key)]['quote']}": {key} for n, key in enumerate(keys, 1)}
    checks = [{"criterion": name, "met": True, "evidence_ids": list(ids)} for name, ids in labels.items()]
    checks.append({"criterion": question, "met": True, "evidence_ids": list(keys)})
    review = Verification(complete=False, explanation="Stopped after review.", checks=checks)
    partial_review.retain_progress(memory, review, [question], set(keys), labels,
                                   lambda check, offered: question == QUESTION and "0" in check.evidence_ids)
    return memory.get("research_partial", {})


@pytest.mark.parametrize("bad", [WRONG, "Rowan Air has a carrying case.", "The price is subject to change."])
def test_positive_claim_vote_does_not_verify_an_unresponsive_observation(bad):
    memory = state(QUESTION, VALUE, bad)
    assert not optimistic(memory, QUESTION, "1").get("claims")
    partial = optimistic(memory, QUESTION, "0", "1")
    assert partial["claims"] == [{"text": VALUE, "evidence_ids": ["0"]}]
    assert partial["verification"]["supported_criteria"] == {QUESTION: ["0"]}
    assert len(memory["evidence"]) == 2


def test_one_real_answer_survives_partial_multi_question_but_only_for_its_actual_subject():
    good = "Somnia has a height of 12 metres."
    memory = state(INTEREST, good, "Brava Junior has a width of 50 metres.")
    result = optimistic(memory, INTEREST, "0", "1")
    assert result["claims"] == [{"text": good, "evidence_ids": ["0"]}]
    assert result["verification"]["missing_criteria"] == [INTEREST]
    assert not result["verification"]["supported_criteria"]


def test_stale_approved_answer_cannot_reenter_after_a_retry():
    memory = state(QUESTION, VALUE, WRONG)
    memory["research_partial"] = {"claims": [{"evidence_ids": ["1"], "text": WRONG}],
                                   "verification": {"supported_criteria": {QUESTION: ["1"]}}}
    partial = optimistic(memory, QUESTION, "0")
    assert partial["claims"] == [{"text": VALUE, "evidence_ids": ["0"]}]


def test_worker_preserves_valid_subset_and_demotes_stale_support_on_restore():
    memory = state(QUESTION, VALUE, WRONG)
    partial = optimistic(memory, QUESTION, "0")
    task = SimpleNamespace(objective=QUESTION, options={"success_criteria": [QUESTION]}, memory=memory)
    assert partial_review.public_partial(task) == partial
    partial["evidence"].append(memory["evidence"][1])
    partial["claims"].append({"text": WRONG, "evidence_ids": ["1"]})
    partial["verification"]["supported_criteria"][QUESTION].append("1")
    answer = partial_review.public_partial(task)
    assert answer["claims"] == [{"text": VALUE, "evidence_ids": ["0"]}]
    assert answer["verification"]["missing_criteria"] == [QUESTION]
    assert not answer["verification"]["supported_criteria"]


@pytest.mark.parametrize("change", ["subject", "veto", "changed_quote", "dispute"])
def test_worker_reconciles_restored_results_against_the_original_request(change):
    memory = state(QUESTION, VALUE, WRONG)
    partial = optimistic(memory, QUESTION, "0")
    task = SimpleNamespace(objective=QUESTION, options={"success_criteria": [QUESTION]}, memory=memory)
    if change == "subject":
        memory["planning"]["specification"]["objective"] = "What is the price of Rowan Air Ultra?"
        partial["claims"][0].update(text=WRONG, evidence_ids=["1"])
        partial["verification"]["supported_criteria"] = {QUESTION: ["1"]}
    elif change == "veto":
        memory["withheld_research_evidence"] = ["0"]
    elif change == "changed_quote":
        memory["evidence"] = deepcopy(memory["evidence"])
        memory["evidence"][0]["quote"] = "Rowan Air costs €69."
    else:
        memory["claim_review"] = {"disputed": True}
    original = deepcopy(memory)
    answer = partial_review.public_partial(task)
    assert memory == original
    assert not answer["claims"] and not answer["verification"].get("supported_criteria")
    assert not answer["verification"]["complete"] and answer["partial"]
    assert answer["source_excerpts"]
