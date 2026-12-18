"""Resume valid observed research, then try optimistic or correct checks."""

import asyncio
import json
from unittest.mock import patch
from common import Namespace, planning
from steps import setup, page, parking, deadline, synopsis, inline, criteria
from completion import decision, completion_digest, publishable, receipt_for


async def selected(func, *args, **kwargs):
    if func.__name__ == "artifact_verification_context":
        return None
    return await inline(func, *args, **kwargs)


async def probe(sc, *, complete, optimistic, omit, restore):
    def faulty(plan):
        for node in plan["subtasks"]:
            if node["kind"] in {"collect", "verify"}:
                node["criteria"] = node["criteria"][:1]

    r = setup(proposal=faulty if omit else None)
    actual = page(1, parking)
    await r.prepare_plan(actual, deterministic=not omit)
    await r.save_research_observation(actual, 1, r.controller, persist=False)
    await r.prepare_plan(actual, deterministic=True)
    if restore:
        r = setup(json.loads(json.dumps(r.memory)))
        await r.prepare_plan(actual, deterministic=True)
    if complete:
        actual = page(2, deadline)
        await r.save_research_observation(actual, 2, r.controller, persist=False)
        await r.prepare_plan(actual, deterministic=True)
    r.controller.page = Namespace(url=actual["url"])
    r.model = Namespace(models_used=set())
    evidence = r.memory["evidence"]
    state = r.memory["planning"]
    out = dict(
        scenario=sc,
        restore=restore,
        expected=complete,
        optimistic=optimistic,
        omit=omit,
        observed=[e["quote"] for e in evidence],
        nodes_before=synopsis(state),
        accepted=False,
        checks=[],
    )

    async def simulated(kind, payload, schema, **kwargs):
        assert kind == "verify"
        checks = []
        for criterion in payload["success_criteria"]:
            if criterion in criteria:
                ids = [row["id"] for row in evidence if criterion in row.get("criteria_hints", ())]
            else:
                ids = [row["id"] for row in evidence if criterion.endswith(row["quote"])]
            checks.append(
                dict(
                    criterion=criterion,
                    met=bool(ids) or optimistic,
                    evidence_ids=ids or ([evidence[0]["id"]] if optimistic else []),
                )
            )
        out["checks"] = checks
        return schema(
            complete=all(c["met"] for c in checks),
            explanation="Evaluated relevant candidates.",
            checks=checks,
        )

    async def checkpoint(controller):
        pass

    r.ask_model = simulated
    r.checkpoint = checkpoint
    done = decision("COMPLETE", claims=[dict(text=e["quote"], evidence_ids=[e["id"]]) for e in evidence])
    try:
        planning.guard(state, done, actual)
        result = await r.complete(done)
        r.memory["completion_digest"] = completion_digest(result)
        valid = publishable(result, r.memory, require_receipt=True)
        out["publishable"] = valid
        if receipt_for:
            from app.agent.effects import check_receipts

            assert check_receipts(None, Namespace(execution_state={}), r)
            receipt = receipt_for(r, Namespace(execution_state={}, snapshot={}), result, publishable=valid)
            valid &= receipt["outcome"] == "verified_complete"
            out["terminal"] = receipt["outcome"]
        out["accepted"] = valid
    except ValueError as exc:
        out["error"] = str(exc)[:200]
    out["nodes_after"] = synopsis(state)
    return out


async def main():
    with patch("app.agent.runner.database_call", selected):
        for name, complete, optimistic, omit in (
            ("truthful-complete", True, False, False),
            ("truthful-partial", False, False, False),
            ("optimistic-check", False, True, False),
            ("optimistic-decomposition", False, False, True),
            ("both", False, True, True),
        ):
            for restore in (False, True):
                print(
                    json.dumps(
                        await probe(
                            name, complete=complete, optimistic=optimistic, omit=omit, restore=restore
                        )
                    )
                )


if __name__ == "__main__":
    asyncio.run(main())
