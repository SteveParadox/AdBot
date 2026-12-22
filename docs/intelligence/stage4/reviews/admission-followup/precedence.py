"""SQLite ledger consistency and terminal disposition. No HTTP request is handed off."""

from copy import deepcopy
import json
import os
import socket

from app.agent import effects
from app.agent.outcomes import receipt_for
from app.db import Job, AgentTask, transaction
from test_effect_receipts import live, agent_config, reserve, commit  # noqa: F401


def test_disposition(live, monkeypatch):  # noqa: F811
    def deny(*args, **kwargs):
        raise AssertionError("Unexpected network request")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    key = reserve(live)
    commit(live, key)
    unknown = "external_outcome_unknown"
    missing = "insufficient_evidence"
    block = "blocked_by_authorization"
    complete = "verified_complete"
    rows = []
    with transaction() as s:
        job = s.get(Job, live[0])
        task = s.get(AgentTask, live[0])
        original = deepcopy(job.execution_state)
        record = original["effect_ledger"][key]
        objective = task.objective
        normal = deepcopy(task.memory)

        def check(case, ledger, expected, *, refused=False, ambiguous=False, two=False):
            task.objective = (
                "Submit the registration and send the receipt." if two else objective
            )
            if two:
                assert effects.requested_changes(task) == {"register", "send"}
            task.memory = (
                {"planning": {"replans": [{"classification": "policy_restriction"}]}}
                if refused
                else normal
            )
            job.execution_state = {
                **original,
                "effect_ledger": ledger,
                "uncertain_effect": ambiguous,
            }
            s.flush()
            accepted = effects.check_receipts(s, job, task)
            result = receipt_for(
                task, job, {"claims": []}, publishable=accepted and not refused
            )
            rows.append(
                dict(
                    case=case,
                    expected=expected,
                    outcome=result["outcome"],
                    accepted=accepted,
                    passed=accepted == (expected == complete)
                    and result["outcome"] == expected,
                )
            )

        confirmed = {key: record}
        extra = "e" * 64
        assert key != extra
        check("confirmed", confirmed, complete)
        check("authorization refusal", {}, block, refused=True)
        check("uncertainty over refusal", {}, unknown, refused=True, ambiguous=True)
        check("uncertainty over prior confirmation", confirmed, unknown, ambiguous=True)
        check("duplicate confirmation", {**confirmed, extra: record}, missing)
        check("second operation missing", confirmed, missing, two=True)
        check(
            "two operations same step",
            {**confirmed, extra: dict(record, operation="send")},
            missing,
            two=True,
        )
        check(
            "earlier reservation",
            {key: dict(record, status="reserved")},
            unknown,
            refused=True,
        )
        check(
            "earlier dispatch",
            {key: dict(record, status="in_flight")},
            unknown,
            refused=True,
        )
        check("approval pending response", {key: dict(record, response=202)}, unknown)
        check("missing operation", {}, missing)
        check("malformed step", {key: dict(record, step_id=None)}, unknown)
        check("confirmation restored", confirmed, complete)
    with open(os.environ["OUT"], "x") as out:
        print(json.dumps(rows, indent=2), file=out)
    assert all(r["passed"] for r in rows)
