"""Synthetic tables. Calls the real runner capture, plan, guard, verification and publication checks."""

import asyncio
import json
from common import Namespace, plan, planning, routing
from counts import rows, receipt_for
from app.agent.contracts import Decision
from app.agent.runner import AgentRunner
from app.agent.claim_review import publishable, completion_digest
from app.security import Policy

URL = "https://example.test/suppliers"


def decision(verb, **kwargs):
    return Decision(
        observation="Observed a supplier table",
        reason="Use current observed listings",
        confidence=1,
        decision=verb,
        expected_result="Bound supplier facts",
        **kwargs,
    )


async def probe(text, criteria, count, expected):
    runner = AgentRunner.__new__(AgentRunner)
    runner.options, state = plan(text, criteria)
    route = routing.select_route(text, runner.options)
    runner.objective, runner.memory, runner.snapshot = text, {"planning": state, "evidence": []}, {}
    runner.model = Namespace(models_used=set())
    runner.policy = Policy(["example.test"])
    runner.enumeration_mode = route.name == "enumeration"
    runner.research_mode = route.name in {"comparison", "research", "informational"} and not route.entity
    runner.dataset_count = lambda: 0
    attempts = []

    async def optimistic(kind, payload, schema, **kwargs):
        attempts.append(kind)
        if kind == "classify":
            return schema(
                records=[
                    {"id": r["id"], "classification": "match", "evidence": 1} for r in payload["records"]
                ]
            )
        if kind == "verify":
            return schema(
                complete=True,
                explanation="List meets the objective",
                checks=[
                    dict(criterion=c, met=True, evidence_ids=["capture-1"])
                    for c in payload["success_criteria"]
                ],
            )
        raise ValueError("Unexpected simulated call")

    async def checkpoint(controller):
        pass

    runner.ask_model = optimistic
    runner.checkpoint = checkpoint
    group = dict(
        id=1,
        kind="table",
        label="Eligible suppliers",
        context=[],
        observed_count=count,
        truncated=False,
        static_table=True,
        records=[
            dict(
                segments=[
                    dict(label="Company", value=f"Company {i}"),
                    dict(label="Description", value="A qualified equipment supplier based in Bristol."),
                ]
            )
            for i in range(count)
        ],
    )
    runner.controller = Namespace(page=Namespace(url=URL), observer=Namespace(structural_groups={1: group}))
    page = dict(url=URL, record_groups=[{"id": 1}], http_status=200)
    log = dict(
        objective=text,
        criteria=criteria,
        expected=expected,
        size=count,
        bounds=state["specification"].get("quantity"),
        route=route.name,
        calls=attempts,
        accepted=False,
    )
    try:
        planning.evaluate(state, page, [])
        cap = decision(
            "CAPTURE_RECORDS",
            capture=dict(
                group=1,
                fields=[dict(name="Company", position=1), dict(name="Description", position=2)],
                identity=1,
            ),
        )
        planning.guard(state, cap, page)
        runner.capture_records(cap, page, runner.controller, 1)
        planning.evaluate(state, page, runner.memory["evidence"])
        complete = decision(
            "COMPLETE", claims=[dict(text="Eligible suppliers", evidence_ids=["capture-1"])]
        )
        planning.guard(state, complete, page)
        result = await runner.complete(complete)
        runner.memory["completion_digest"] = completion_digest(result)
        valid = publishable(result, runner.memory, require_receipt=True)
        log.update(
            publishable=valid,
            completed_nodes=sum(n["status"] == "completed" for n in state["plan"]["subtasks"]),
            projected=len(result.get("structured_records", [])),
        )
        if receipt_for:
            from app.agent.effects import check_receipts

            assert check_receipts(None, Namespace(execution_state={}), runner)
            check = receipt_for(
                runner, Namespace(execution_state={}, snapshot={}), result, publishable=valid
            )
            log.update(terminal=check["outcome"])
            valid &= check["outcome"] == "verified_complete"
        log["accepted"] = valid
    except ValueError as exc:
        log["error"] = str(exc)[:210]
    return log


async def main():
    for row in rows:
        print(json.dumps(await probe(*row)))


if __name__ == "__main__":
    asyncio.run(main())
