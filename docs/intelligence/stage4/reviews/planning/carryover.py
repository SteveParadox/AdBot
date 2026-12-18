"""Compare retained candidates with a repeated, overlapping or contrary later capture."""

import asyncio
from dataclasses import asdict
import json
from unittest.mock import patch
from common import Namespace, plan, planning, routing
from completion import decision, AgentRunner, Policy, receipt_for, completion_digest, publishable
from branches import selected

objective = "List 2 distinct active equipment suppliers."
active = "Active equipment supplier with a current service area."
former = "Registration revoked. No longer an active equipment supplier."
unknown = "Eligibility review is pending."
first = ("Owl", active)
other = ("Kite", active)
third = ("Finch", active)
cases = [
    ("novel", False, [other], True),
    ("mirror", False, [first, other], True),
    ("mirror", True, [first, other], True),
    ("withdrawn-alone", False, [other], False),
    ("withdrawn-alone", True, [other], False),
    ("withdrawn", False, [("Owl", former), other], False),
    ("withdrawn", True, [("Owl", former), other], False),
    ("uncertain", True, [("Owl", unknown), other], False),
    ("withdrawn-alternatives", False, [("Owl", former), other, third], True),
    ("withdrawn-alternatives", True, [("Owl", former), other, third], True),
    ("disputed-in-batch", False, [first, ("Owl", former), other], False),
    ("disputed-in-batch", True, [first, ("Owl", former), other], False),
]


def group(records):
    return dict(
        id=1,
        kind="row",
        label="Supplier register",
        context=[],
        observed_count=len(records),
        truncated=False,
        static_table=True,
        records=[
            dict(
                segments=[
                    dict(label="Company", value=company),
                    dict(label="Description", value=description),
                ]
            )
            for company, description in records
        ],
    )


def runner(snapshot, log):
    r = AgentRunner.__new__(AgentRunner)
    r.objective = objective
    r.options, state = plan(objective)
    route = routing.select_route(objective, r.options)
    assert route.name == "enumeration"
    r.snapshot = {"allowed_domains": ["example.test"]}
    r.memory = snapshot or {"evidence": [], "visited_urls": [], "execution_route": asdict(route)}
    r.model = Namespace(models_used=set())
    r.enumeration_mode = True
    r.research_mode = False
    r.policy = Policy(["example.test"])
    r.controller = Namespace()

    async def checkpoint(controller):
        pass

    r.checkpoint = checkpoint

    async def provider(kind, payload, schema, **kwargs):
        if kind == "classify":
            positions = []
            for row in payload["records"]:
                label = (
                    "excluded"
                    if former in row["excerpts"]
                    else "unknown"
                    if unknown in row["excerpts"]
                    else "match"
                )
                positions.append(
                    dict(id=row["id"], classification=label, evidence=0 if label == "unknown" else 1)
                )
            log.append(dict(kind=kind, labels=[row["classification"] for row in positions]))
            return schema(records=positions)
        assert kind == "verify"
        candidates = list(payload["captured_records"]["records"].values())
        names = [row["identity"] for row in candidates]
        available = len(set(names)) >= 2
        log.append(dict(kind=kind, candidates=names, offered=[row["quote"] for row in payload["evidence"]]))
        checks = []
        for c in payload["success_criteria"]:
            met = available or c != objective
            checks.append(
                dict(
                    criterion=c,
                    met=met,
                    evidence_ids=[source["id"] for source in payload["evidence"]] if met else [],
                )
            )
        return schema(
            complete=available,
            checks=checks,
            explanation="Count distinct candidates from the supplied filtered view.",
        )

    r.ask_model = provider
    return r


async def submit(r, batch, url, step):
    grp = group(batch)
    r.controller.observer = Namespace(structural_groups={1: grp})
    r.controller.page = Namespace(url=url)
    page = dict(
        url=url,
        http_status=200,
        record_groups=[{"id": 1}],
        title="Register",
        headings=["Supplier register"],
    )
    await r.prepare_plan(page, deterministic=True)
    state = r.memory["planning"]
    cap = decision(
        "CAPTURE_RECORDS",
        capture=dict(
            group=1,
            fields=[dict(name="Company", position=1), dict(name="Description", position=2)],
            identity=1,
        ),
    )
    planning.guard(state, cap, page)
    r.capture_records(cap, page, r.controller, step)
    await r.prepare_plan(page, deterministic=True)
    done = decision(
        "COMPLETE", claims=[dict(text="Active equipment suppliers", evidence_ids=[f"capture-{step}"])]
    )
    planning.guard(state, done, page)
    return await r.complete(done)


async def probe(name, same, batch, expected, restore):
    log = []
    r = runner(None, log)
    url = "https://example.test/a"
    out = dict(
        scenario=name,
        same_url=same,
        resumed=restore,
        second_batch=batch,
        expected=expected,
        accepted=False,
        log=log,
    )
    try:
        await submit(r, [first], url, 1)
        raise AssertionError("First pass should retain, not complete")
    except ValueError as exc:
        out["first_error"] = str(exc)[:200]
    out["retained"] = [
        row["identity"] for row in r.memory.get("research_partial", {}).get("structured_records", [])
    ]
    if name == "withdrawn-alone":
        out["middle_batch"] = [("Owl", former)]
        try:
            await submit(r, out["middle_batch"], url if same else "https://example.test/contrary", 2)
            raise AssertionError("A withdrawn supplier cannot complete the list")
        except ValueError as exc:
            out["middle_error"] = str(exc)[:200]
        out["kept_after_revocation"] = [
            row["identity"] for row in r.memory.get("research_partial", {}).get("structured_records", [])
        ]
    if restore:
        r = runner(json.loads(json.dumps(r.memory)), log)
    try:
        result = await submit(r, batch, url if same else "https://example.test/b", 3)
        r.memory["completion_digest"] = completion_digest(result)
        valid = publishable(result, r.memory, require_receipt=True)
        names = [row["identity"] for row in result["structured_records"]]
        out.update(publishable=valid, published=names, unique=len(names) == len(set(names)))
        if receipt_for:
            from app.agent.effects import check_receipts

            assert check_receipts(None, Namespace(execution_state={}), r)
            receipt = receipt_for(r, Namespace(execution_state={}, snapshot={}), result, publishable=valid)
            out["terminal"] = receipt["outcome"]
            valid &= receipt["outcome"] == "verified_complete"
        out["accepted"] = valid
    except ValueError as exc:
        out["error"] = str(exc)[:220]
        out["retained_after"] = [
            row["identity"] for row in r.memory.get("research_partial", {}).get("structured_records", [])
        ]
    if name.startswith("withdrawn") or name in {"disputed-in-batch", "uncertain"}:
        out["contains_disputed"] = out["accepted"] and "Owl" in out["published"]
    out["correct"] = (
        out["accepted"] == expected and not out.get("contains_disputed") and out.get("unique", True)
    )
    return out


async def main():
    with patch("app.agent.runner.database_call", selected):
        for row in cases:
            for resume in (False, True):
                print(json.dumps(await probe(*row, resume)))


if __name__ == "__main__":
    asyncio.run(main())
