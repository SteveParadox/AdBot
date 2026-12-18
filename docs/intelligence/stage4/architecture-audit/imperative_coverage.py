"""Measure objective coverage independently of how a verifier is prompted.

Inputs are synthetic. Compare a real observation that answers a request to
one that is true of the same subject and fails to supply the required detail.
"""

import asyncio
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from pytest import MonkeyPatch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_controls import AgentRunner, conftest, enqueue, revision, snapshot, worker  # noqa: E402
from app.agent.claim_review import completion_digest  # noqa: E402
from app.agent.contracts import Decision, Verification  # noqa: E402
from app.concurrency import database_call  # noqa: E402

PAIRS = (
    ("State the price of the Alder clock.", "The Alder clock costs €29.", "The Alder clock uses a battery."),
    ("Give the price of the Cedar set.", "The Cedar set costs £109.", "The Cedar set contains three pieces."),
    ("Provide the weight of the Nimbus pack.", "The Nimbus pack weighs 2 kg.", "The Nimbus pack has six pockets."),
    ("Show the height of the Maple post.", "The Maple post is 55 cm tall.", "The Maple post is 55 cm wide."),
    ("Confirm the price and weight of the Elgin kettle.", "The Elgin kettle costs £17 and weighs 2 kg.",
     "The Elgin kettle costs £17."),
    ("Return the price of the Ridge pass.", "The Ridge pass costs $20.", "The Ridge pass covers a round trip."),
    ("State the closing time of the Fern Club.", "The Fern Club closes at 19:00.", "The Fern Club opens at 09:00."),
    ("Give the cost of the Turner bike.", "The Turner bike costs £120.", "The Turner bike saves £55."),
    ("Report the price of a Slate tray.", "A Slate tray costs $25.", "A Slate tray is 25 cm wide."),
    ("Open the catalog then state the price of the Cara bag.", "The Cara bag costs €110.", "The Cara bag is blue."),
)


async def trial(question, quote, expected, *, include_research=False):
    with (MonkeyPatch.context() as patch, contextmanager(conftest.database.__wrapped__)(),
          contextmanager(conftest.client.__wrapped__)() as client):
        job_id, token = enqueue(client, patch, question, memory_enabled=False)
        trace = {"objective": question, "quote": quote, "expected_answer": expected,
                 "verifier_calls": 0, "before_handoff": False}

        async def simulated(runner):
            url = runner.snapshot["base_url"]
            runner.controller = SimpleNamespace(page=SimpleNamespace(url=url), tabs={}, active="main")
            runner.memory["evidence"] = [{"id": "proof", "url": url, "step_id": 1, "quote": quote}]

            async def verify(kind, payload, schema, **kwargs):
                assert kind == "verify"
                trace["verifier_calls"] += 1
                return Verification(complete=True, explanation="The quoted fact was observed.", checks=[
                    {"criterion": item, "met": True, "evidence_ids": ["proof"]} for item in payload["success_criteria"]
                ])

            runner.ask_model = verify
            route = await runner.execution_route()
            trace["route"] = route.name
            research = route.name in {"informational", "research"}
            if route.name not in {"general", "workflow", "navigation"} and not (include_research and research):
                return
            runner.research_mode = research
            runner.informational_mode = route.name == "informational"
            await database_call(runner.persist_resolved_budget, route)
            await runner.prepare_plan({"url": url, "title": "Catalog", "headings": []}, deterministic=True)
            decision = Decision(decision="COMPLETE", observation=quote, expected_result="Verified value",
                                reason="Confirm the observation", confidence=1,
                                claims=[{"text": quote, "evidence_ids": ["proof"]}])
            try:
                result = await runner.complete(decision)
            except ValueError as exc:
                if include_research:
                    trace["decline"] = str(exc)[:220]
                raise
            runner.memory["completion_digest"] = completion_digest(result)
            await runner.checkpoint(runner.controller)
            runner.verified_result = result
            trace["before_handoff"] = result["verification"]["complete"]

        patch.setattr(AgentRunner, "run", simulated)
        await worker.execute(job_id, token)
        status, published, events, state = snapshot(job_id)
        return {**trace, "status": status, "published": published, "goal_verified": "goal_verified" in events,
                "outcome": state.get("objective_outcome", {}).get("outcome")}


if __name__ == "__main__":
    print(json.dumps({
        "revision": revision,
        "protocol": "general and workflow objective verification only",
        "results": [asyncio.run(trial(question, quote, ok)) for question, good, bad in PAIRS
                    for quote, ok in ((good, True), (bad, False))],
    }, indent=2))
