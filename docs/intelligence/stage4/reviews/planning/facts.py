"""Runner and publication replay with exact excerpts from simulated public pages."""

import asyncio
import json
from common import Namespace, plan, planning, routing
from completion import decision, AgentRunner, Policy, completion_digest, publishable, receipt_for

facts = [
    "Cedar Library opens on Wednesday.",
    "Cedar Library has a rooftop garden.",
    "Cedar Library offers local history tours.",
]
cases = [
    ("Find the opening day of Cedar Library.", 1, True),
    ("Find one fact about Cedar Library.", 1, True),
    ("Give one fact about Cedar Library.", 1, True),
    ("Provide exactly one fact about Cedar Library.", 1, True),
    ("Show one detail about Cedar Library.", 1, True),
    ("Find two facts about Cedar Library.", 2, True),
    ("Provide 2 facts about Cedar Library.", 2, True),
    ("Give two facts about Cedar Library.", 1, False),
    ("Find two facts about Cedar Library.", 3, True),
    ("Provide two facts about Cedar Library.", 0, False),
    ("Find the opening day of Cedar Library.", 0, False),
    ("When does Cedar Library open?", 1, True),
    ("When does Cedar Library open?", 0, False),
    ("Find a fact about Cedar Library.", 1, True),
    ("What are two facts about Cedar Library?", 1, False),
    ("What are two facts about Cedar Library?", 2, True),
]
URL = "https://example.test/visit"


async def probe(text, k, expected):
    runner = AgentRunner.__new__(AgentRunner)
    runner.options, state = plan(text)
    route = routing.select_route(text, runner.options)
    statements = (
        facts[:k]
        if k
        else [facts[1]]
        if "opening" in text or "open?" in text
        else ["Oak Library has a rooftop garden."]
    )
    evidence = [
        dict(id=f"e{i}", url=URL, step_id=i, quote=t, verification_status="unverified")
        for i, t in enumerate(statements, 1)
    ]
    runner.objective = text
    runner.memory = {"planning": state, "evidence": evidence}
    runner.snapshot = {}
    runner.model = Namespace(models_used=set())
    runner.policy = Policy(["example.test"])
    runner.enumeration_mode = route.name == "enumeration"
    runner.research_mode = route.name in {"comparison", "research", "informational"} and not route.entity
    runner.factual_lookup = route.name == "informational"
    runner.recommendation_mode = route.name == "recommendation"
    runner.comparison_mode = route.name == "comparison"
    runner.controller = Namespace(page=Namespace(url=URL))
    runner.dataset_count = lambda: 0
    calls = []

    async def optimistic(kind, payload, schema, **kwargs):
        calls.append(kind)
        assert kind == "verify"
        checks = []
        for c in payload["success_criteria"]:
            refs = [r["id"] for r in evidence if not c.startswith("Claim ") or c.endswith(r["quote"])]
            checks.append(dict(criterion=c, met=True, evidence_ids=refs))
        return schema(complete=True, explanation="Observed library facts", checks=checks)

    async def checkpoint(controller):
        pass

    runner.ask_model = optimistic
    runner.checkpoint = checkpoint
    page = dict(url=URL, http_status=200)
    action = decision("COMPLETE", claims=[dict(text=e["quote"], evidence_ids=[e["id"]]) for e in evidence])
    out = dict(
        objective=text,
        facts=statements,
        expected=expected,
        bounds=state["specification"].get("quantity"),
        route=route.name,
        accepted=False,
        calls=calls,
    )
    try:
        planning.evaluate(state, page, evidence)
        planning.guard(state, action, page)
        result = await runner.complete(action)
        runner.memory["completion_digest"] = completion_digest(result)
        valid = publishable(result, runner.memory, require_receipt=True)
        out["publishable"] = valid
        if receipt_for:
            from app.agent.effects import check_receipts

            assert check_receipts(None, Namespace(execution_state={}), runner)
            check = receipt_for(
                runner, Namespace(execution_state={}, snapshot={}), result, publishable=valid
            )
            out["terminal"] = check["outcome"]
            valid &= check["outcome"] == "verified_complete"
        out["accepted"] = valid
    except ValueError as exc:
        out["error"] = str(exc)[:220]
    return out


async def main():
    for row in cases:
        print(json.dumps(await probe(*row)))


if __name__ == "__main__":
    asyncio.run(main())
