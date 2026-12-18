"""Compile and track controlled report rows. Omit SQL and simulate durable navigation only."""

import json
from unittest.mock import patch, Mock
from contextlib import nullcontext
from copy import deepcopy
from common import Namespace, plan, planning, routing
from app.agent import reports
from app.agent.claim_review import completion_digest, publishable
from app.agent.report_contract import compile_report
from app.agent.outcomes import receipt_for, bind_capture
from app.agent.effects import check_receipts
from app.security import Policy

URL = "https://example.test/list"
first = "List 1 supplier where Region is Bay. Include Supplier, Region and "
again = ". Recheck once for changes."
ids = "List 2 distinct suppliers where Fee <= 30. Include "
rows = [
    (
        "identity-fee",
        ids + "Fee, Supplier and Region.",
        [("15", "Owl", "Bay"), ("30", "Owl", "Bay")],
        None,
        False,
        None,
    ),
    (
        "identity-region",
        ids + "Region, Supplier and Fee.",
        [("Bay", "Owl", "15"), ("Vale", "Owl", "30")],
        None,
        False,
        None,
    ),
    (
        "identity-true",
        ids + "Supplier, Region and Fee.",
        [("Owl", "Bay", "15"), ("Hawk", "Bay", "30")],
        None,
        True,
        None,
    ),
    (
        "identity-disputed",
        ids + "Supplier, Region and Fee.",
        [("Owl", "Bay", "15"), ("Owl", "Bay", "30")],
        None,
        False,
        None,
    ),
    (
        "unit-filter",
        "List 1 supplier where Unit is MW. Include Supplier and Unit.",
        [("Owl", "mW")],
        None,
        False,
        None,
    ),
    (
        "unit-filter-true",
        "List 1 supplier where Unit is MW. Include Supplier and Unit.",
        [("Owl", "MW")],
        None,
        True,
        None,
    ),
    (
        "unit-conflict",
        first + "Rating.",
        [("Owl", "Bay", "10 mW"), ("Owl", "Bay", "10 MW")],
        None,
        False,
        None,
    ),
    (
        "unit-recheck",
        first + "Rating" + again,
        [("Owl", "Bay", "10 mW")],
        [("Owl", "Bay", "10 MW")],
        True,
        1,
    ),
    (
        "unit-changed",
        first + "Rating" + again,
        [("Owl", "Bay", "10 mW")],
        [("Owl", "Bay", "50 mW")],
        True,
        1,
    ),
    (
        "unit-identical",
        first + "Rating" + again,
        [("Owl", "Bay", "10 mW")],
        [("Owl", "Bay", "10 mW")],
        True,
        0,
    ),
    (
        "date-comparison",
        "List 1 supplier where Deadline is after 2028-02-28. Include Supplier and Deadline.",
        [("Owl", "2028-02-29")],
        None,
        True,
        None,
    ),
    (
        "date-invalid",
        "List 1 supplier where Deadline is after 2028-02-28. Include Supplier and Deadline.",
        [("Owl", "2028-02-30")],
        None,
        False,
        None,
    ),
    (
        "date-change",
        first + "Deadline" + again,
        [("Owl", "Bay", "2028-02-29")],
        [("Owl", "Bay", "2028-03-01")],
        True,
        1,
    ),
    (
        "not-closed",
        "List 1 supplier where Status is not Closed. Include Supplier and Status.",
        [("Owl", "Closed indefinitely")],
        None,
        False,
        None,
    ),
    (
        "not-zero",
        "List 1 supplier where Fee != 0. Include Supplier and Fee.",
        [("Owl", "0 USD")],
        None,
        False,
        None,
    ),
    (
        "fee-negative",
        "List 1 supplier where Fee <= 0. Include Supplier and Fee.",
        [("Owl", "-0.01")],
        None,
        True,
        None,
    ),
    (
        "fee-same",
        "List 1 supplier where Fee != 30. Include Supplier and Fee.",
        [("Owl", "30")],
        None,
        False,
        None,
    ),
]


def probe(name, text, initial, recheck, expected, delta):
    options, state = plan(text)
    spec = compile_report(text, options)
    route = routing.select_route(text, options)
    state["route"] = route.name
    runner = Namespace(
        id="local-review",
        token=None,
        policy=Policy(["example.test"]),
        memory={"planning": state, "visited_urls": [URL], "evidence": []},
        objective=text,
        options=options,
    )
    snapshots = []
    info = dict(
        name=name,
        objective=text,
        expected=expected,
        expected_changes=delta,
        accepted=False,
        route=route.name,
        initial=initial,
        second=recheck,
    )
    if not spec or route.name != "report":
        return {**info, "error": "unsupported"}
    info["identity"] = spec.identity
    try:
        for step, data in [(1, initial), (3, recheck)]:
            if data is None:
                continue
            grp = dict(
                id=2,
                kind="row",
                label=spec.subject,
                observed_count=len(data),
                static_table=True,
                truncated=False,
                records=[
                    dict(
                        segments=[
                            dict(label=label, value=value)
                            for label, value in zip(spec.columns, row, strict=True)
                        ]
                    )
                    for row in data
                ],
            )
            page = dict(url=URL, http_status=200, record_groups=[{"id": 2}])
            observer = Namespace(structural_groups={2: grp})
            if step == 3:
                change = reports.propose(runner, spec, page, {})
                assert change.decision == "NAVIGATE" and change.url == URL
                snapshots.append(
                    Namespace(
                        id=2, status="succeeded", decision=change.model_dump(), outcome={"after_url": URL}
                    )
                )
                runner.memory["report_recheck_step"] = 2
            planning.evaluate(state, page, runner.memory["evidence"])
            projections = reports.observe(spec, page, observer)
            decision = reports.propose(runner, spec, page, projections)
            assert decision.decision == "CAPTURE_RECORDS"
            planning.guard(state, decision, page)
            snapshots.append(
                Namespace(
                    id=step, status="succeeded", decision=decision.model_dump(), observation=deepcopy(page)
                )
            )
            source, records = reports.capture(runner, spec, page, decision.capture, projections, step)
            bind_capture(runner.memory, source, records)
            reports.retain(spec, runner.memory)
        planning.evaluate(state, page, runner.memory["evidence"])
        info.update(provisional=runner.memory["quantity_review"]["verified_count"])
        action = reports.propose(runner, spec, page, {})
        if action.decision != "COMPLETE":
            return {**info, "action": action.decision}
        planning.guard(state, action, page)
        session = Mock()
        succeeded = [s.id for s in snapshots if s.decision["decision"] == "CAPTURE_RECORDS"]
        session.scalars.side_effect = [succeeded, snapshots]
        with (
            patch.object(reports, "transaction", lambda: nullcontext(session)),
            patch.object(reports, "owned_job", return_value=None),
        ):
            result = reports.complete(runner, spec, page)
        info["observed_step_receipts"] = len(snapshots)
        assert check_receipts(None, Namespace(execution_state={}), runner)
        runner.memory["completion_digest"] = completion_digest(result)
        valid = publishable(result, runner.memory, require_receipt=True)
        outcome = receipt_for(runner, Namespace(execution_state={}, snapshot={}), result, publishable=valid)
        info.update(
            changes=len(result["report"]["changes"]),
            terminal=outcome["outcome"],
            publishable=valid,
            accepted=valid and outcome["outcome"] == "verified_complete",
            duplicates=result["report"]["duplicates"],
            disputed=result["report"]["disputed"],
        )
    except (ValueError, RuntimeError) as exc:
        info["error"] = str(exc)[:190]
    return info


if __name__ == "__main__":
    for row in rows:
        print(json.dumps(probe(*row)))
