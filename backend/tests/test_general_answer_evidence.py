"""A route hint cannot switch off independent objective verification."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent.claim_review import publishable
from app.agent.contracts import Decision, Verification
from app.agent.runner import AgentRunner
from app.jobs import claim
from test_agent import agent_config, new_task  # noqa: F401


@pytest.mark.parametrize("question,answer,satisfied", [
    ("Why did Ridge Station close?", "Ridge Station closed on Sunday.", False),
    ("Why did Ridge Station close?", "Ridge Station closed because of flooding.", True),
    ("Does Rye operate Elm?", "Elm operates Rye.", False),
    ("Does Rye operate Elm?", "Rye operates Elm.", True),
    ("Where did the Pearl lighthouse stand?", "The Pearl lighthouse stood for fifty years.", False),
    ("What is the cost of the Fir pass?", "The Fir pass costs £12.", True),
    ("What is the cost of the Fir pass?", "The Fir pass includes breakfast.", False),
    ("Give the cost of the Fir pass.", "The Fir pass costs £12.", True),
    ("Give the cost of the Fir pass.", "The Fir pass includes breakfast.", False),
    ("Tell me the Fir pass's price.", "The Fir pass costs £12.", True),
    ("Tell me the Fir pass's price.", "The Fir pass includes breakfast.", False),
    ("Open the brochure then check the rate of the Iris plan.", "The Iris plan rate is 7 percent.", True),
    ("Open the brochure then check the rate of the Iris plan.", "The Iris plan was launched last year.", False),
    ("Return the price of the Fir pass", "The Fir pass saves £12.", False),
    ("Report the identifier and status of the Fir pass", "The Fir pass identifier is F55.", False),
    ("What is the price of a Fir pass", "The Fir pass is valid on weekday evenings.", False),
])
async def test_general_route_needs_the_requested_fact(client, target, agent_config,  # noqa: F811
                                                      question, answer, satisfied):
    new_task(client, target, objective=question, memory_enabled=False)
    worker = AgentRunner(*claim())
    worker.controller = SimpleNamespace(page=SimpleNamespace(url=target["base_url"]))
    worker.memory["execution_route"] = {"name": "general"}
    worker.memory["evidence"] = [dict(id="a", step_id=1, url=target["base_url"], quote=answer)]
    worker.research_mode = False
    await worker.prepare_plan({"url": target["base_url"], "title": "Information", "headings": []}, deterministic=True)
    worker.checkpoint = AsyncMock()

    async def optimistic(kind, payload, schema):
        assert kind == "verify"
        return Verification(complete=True, explanation="The cited sentence was observed.",
                            checks=[dict(criterion=c, met=True, evidence_ids=["a"])
                                    for c in payload["success_criteria"]])

    worker.ask_model = optimistic
    decision = Decision(decision="COMPLETE", observation="Observed sentence", reason="Cite the sentence",
                        expected_result="A supported answer", confidence=1,
                        claims=[dict(text=answer, evidence_ids=["a"])])
    if not satisfied:
        with pytest.raises(ValueError, match="Goal verification incomplete"):
            await worker.complete(decision)
        return
    result = await worker.complete(decision)
    assert result["verification"]["complete"]
    assert publishable(result, worker.memory)
    worker.memory["planning"]["specification"]["objective"] = "When did Cedar City reopen?"
    assert not publishable(result, worker.memory)
