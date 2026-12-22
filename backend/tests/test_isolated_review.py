"""Independent narrow reviews may replace a malformed grouped vote, never a denial."""
from types import SimpleNamespace

import pytest

from app.agent.claim_review import publishable
from app.agent.contracts import Decision, Verification
from app.agent.model import ModelBudgetExceeded
from app.agent.partial_review import retain_progress
from app.agent.runner import AgentRunner


def case(grouped=True, fault=None):
    runner = object.__new__(AgentRunner)
    facts = {"a": "Norwick costs €17.", "b": "Norwick includes delivery."}
    claims = [{"text": value, "evidence_ids": [key]} for key, value in facts.items()]
    if fault == "contradiction":
        facts["c"] = "Norwick costs €62."
    runner.memory = {"evidence": [
        {"id": k, "url": "https://example.test/" + k, "quote": v, "step_id": i, "task_relevance": 1}
        for i, (k, v) in enumerate(facts.items(), 1)]}
    runner.snapshot = {}
    runner.options = {}
    runner.controller = None
    runner.model = SimpleNamespace(models_used=set())
    runner.objective = "What does Norwick cost?"
    runner.research_mode = runner.factual_lookup = True
    runner.research_criteria = lambda: [runner.objective]
    runner.research_check_supported = lambda c, ids: c.met and bool(c.evidence_ids)
    runner.artifact_verification_context = lambda: None
    calls = []

    async def ask(kind, payload, schema, **kwargs):
        assert kind == "verify" and schema == Verification
        calls.append(payload)
        narrow = len(payload["success_criteria"]) == 1
        if narrow and fault == "permission":
            raise PermissionError("Access withdrawn")
        if narrow and fault == "budget":
            raise ModelBudgetExceeded("No verification budget")
        checks = []
        for label in payload["success_criteria"]:
            ids = ["a", "b"]
            met = True
            if label != runner.objective:
                if narrow or not grouped or fault == "first_valid" and label.startswith("Claim 1:"):
                    ids = [claims[int(label[6]) - 1]["evidence_ids"][0]]
                if narrow and fault == "still_grouped":
                    ids = ["a", "b"]
                if not narrow and fault == "wrong":
                    ids = ["b"]
                if not narrow and fault == "invented":
                    ids.append("ghost")
                if fault == ("denied" if narrow else "prior_denial"):
                    met = False
            checks.append({"criterion": label, "met": met, "evidence_ids": ids})
        if fault == "repeated":
            checks[-1] = checks[1]
        return Verification(complete=fault != "incomplete", checks=checks, explanation="Test verdict")

    async def checkpoint(_controller):
        pass

    runner.ask_model = ask
    runner.checkpoint = checkpoint
    decision = Decision(decision="COMPLETE", observation="Read the catalog", reason="Answer",
                        confidence=1, expected_result="Product pricing", claims=claims)
    return runner, decision, calls


@pytest.mark.parametrize("grouped", [False, True])
async def test_only_narrow_reapprovals_can_replace_grouped_ids(grouped):
    runner, decision, calls = case(grouped)
    result = await runner.complete(decision)
    runner.memory["planning"] = {
        "route": "research", "specification": {"objective": runner.objective, "success_criteria": [runner.objective]},
        "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]},
    }
    assert publishable(result, runner.memory)
    assert len(calls) == (3 if grouped else 1)
    for i, payload in enumerate(calls[1:]):
        assert payload["claims"] == [decision.claims[i].model_dump()]
        assert payload["success_criteria"] == [calls[0]["success_criteria"][i + 1]]
        assert [row["id"] for row in payload["evidence"]] == decision.claims[i].evidence_ids
        assert "task_relevance" not in payload["evidence"][0]


@pytest.mark.parametrize("fault", ["budget", "prior_denial", "invented", "wrong", "denied", "still_grouped", "contradiction"])
async def test_no_recovery_override(fault):
    runner, decision, calls = case(fault=fault)
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await runner.complete(decision)
    if fault in {"prior_denial", "invented", "wrong"}:
        assert len(calls) == 1
    if fault in {"budget", "denied", "still_grouped"}:
        assert len(calls) == 2
    if fault == "contradiction":
        assert runner.memory["claim_review"]["disputed"]
    claims = runner.memory.get("research_partial", {}).get("claims", [])
    assert claims == ([decision.claims[1].model_dump()] if fault == "wrong" else [])


def test_duplicate_partial_excerpts_keep_provenance_and_owner():
    memory = {"evidence": [{"id": key, "quote": "Service is suspended.", "heading": owner}
                           for key, owner in zip("abc", ["East", "East", "West"], strict=True)]}
    vote = Verification(complete=False, checks=[{"criterion": "status", "met": True, "evidence_ids": list("abc")}],
                        explanation="Coverage incomplete")
    retain_progress(memory, vote, ["status"], set("abc"), {}, lambda *_: True)
    partial = memory["research_partial"]
    assert [c["evidence_ids"] for c in partial["claims"]] == [["a", "b"], ["c"]]
    assert partial["evidence"] == memory["evidence"]


@pytest.mark.parametrize("fault", ["repeated", "incomplete", "withheld", "disputed", "limit", "calls"])
async def test_previous_vetoes_and_missing_positive_votes_block_group_recovery(fault):
    runner, decision, calls = case(fault=fault)
    if fault == "withheld":
        runner.memory["withheld_research_evidence"] = ["a"]
    if fault == "disputed":
        runner.memory["claim_review"] = {"disputed": True}
    if fault == "calls":
        runner.memory.update(adaptive_budget={"max_model_calls": 1}, model_requests=[{"purpose": "verify"}])
    if fault == "limit":
        runner.isolated_reviews = 2
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await runner.complete(decision)
    assert len(calls) == 1
    assert not runner.memory.get("research_partial", {}).get("claims")


async def test_previously_valid_claim_is_not_reopened():
    runner, decision, calls = case(fault="first_valid")
    result = await runner.complete(decision)
    assert result["verification"]["complete"]
    assert len(calls) == 2
    assert calls[1]["claims"] == [decision.claims[1].model_dump()]


async def test_one_remaining_review_only_retains_the_newly_approved_excerpt():
    runner, decision, calls = case()
    runner.isolated_reviews = 1
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await runner.complete(decision)
    assert len(calls) == 2
    assert runner.isolated_reviews == 2
    assert runner.memory["research_partial"]["claims"] == [decision.claims[0].model_dump()]


async def test_missing_permission_is_terminal():
    runner, decision, calls = case(fault="permission")
    with pytest.raises(PermissionError, match="withdrawn"):
        await runner.complete(decision)
    assert len(calls) == 2
    assert "claim_review" not in runner.memory


async def test_missing_observation_fails_before_verification():
    runner, decision, calls = case()
    decision.claims[0].evidence_ids = ["invented"]
    with pytest.raises(ValueError, match="unobserved"):
        await runner.complete(decision)
    assert not calls


@pytest.mark.parametrize(("fault", "dispatch", "retained"), [
    ("first_valid", 2, ["a"]),
    (None, 2, []),
    (None, 3, ["a"]),
    ("contradiction", 3, []),
])
async def test_interrupted_review_checkpoints_only_prior_approved_excerpts(fault, dispatch, retained):
    from app.agent.model import ModelProvidersUnavailable

    runner, decision, calls = case(fault=fault)
    original = runner.ask_model
    outage = ModelProvidersUnavailable([{"provider": "fixture", "reason": "timeout"}])
    checkpoints = []

    async def ask(*args, **kwargs):
        if len(calls) + 1 == dispatch:
            raise outage
        return await original(*args, **kwargs)

    async def checkpoint(controller):
        checkpoints.append(runner.memory.get("research_partial", {}))

    runner.ask_model = ask
    runner.checkpoint = checkpoint
    with pytest.raises(ModelProvidersUnavailable) as caught:
        await runner.complete(decision)
    assert caught.value is outage
    assert len(checkpoints) == 1
    partial = checkpoints[0]
    assert not partial.get("verification", {}).get("complete")
    assert [key for claim in partial.get("claims", ()) for key in claim["evidence_ids"]] == retained
    if fault == "contradiction":
        assert runner.memory["claim_review"]["disputed"]
    else:
        assert set(runner.memory["withheld_research_evidence"]) == {"a", "b"} - set(retained)


@pytest.mark.parametrize("failure", ["ModelRefusal", "ModelUnclearRejection", "ModelDeadlineExceeded",
                                     "ModelAccountingError"])
async def test_terminal_failure_during_isolated_review_stops_immediately(failure):
    from app.agent import model

    runner, decision, calls = case()
    original = runner.ask_model
    error = getattr(model, failure)("stop")

    async def ask(*args, **kwargs):
        if kwargs.get("isolated_review"):
            raise error
        return await original(*args, **kwargs)

    runner.ask_model = ask
    with pytest.raises(type(error)) as caught:
        await runner.complete(decision)
    assert caught.value is error
    assert len(calls) == 1
    assert not runner.memory.get("research_partial")
    assert "claim_review" not in runner.memory
