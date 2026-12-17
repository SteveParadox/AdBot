"""Inject late changes into a previously confirmed verification snapshot inside an isolated worker."""

import asyncio
import copy
import json
import os
import sys


def snapshot(runner, payload):
    from app.agent.claim_review import completion_digest

    memory = copy.deepcopy(runner.memory)
    for item in memory["evidence"]:
        item["verification_status"] = "verified"
    memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    checks = [
        {"criterion": f"Claim {i}: {claim['text']}", "met": True, "evidence_ids": claim["evidence_ids"]}
        for i, claim in enumerate(payload["claims"], 1)
    ]
    cited = {key for claim in payload["claims"] for key in claim["evidence_ids"]}
    result = {
        "claims": payload["claims"],
        "verification": {"complete": True, "checks": checks, "explanation": "Proposed draft"},
        "evidence": [copy.deepcopy(item) for item in memory["evidence"] if item["id"] in cited],
    }
    memory["completion_digest"] = completion_digest(result)
    return memory, result


def mutate(original, change, contrary):
    state = copy.deepcopy(original)
    if change.startswith("legacy_"):
        state.pop("review_stamp", None)
        receipt = state["claim_review"]
        keys = ("mode", "assertions", "observations", "used", "maximum", "findings", "vetoes")
        state["claim_review"] = {"version": 1, **{k: receipt[k] for k in keys}}
        change = change.removeprefix("legacy_")
    evidence = state["evidence"]
    if change == "append":
        evidence.append(dict(evidence[-1], id="5", step_id=5, url="https://example.invalid/5", quote=contrary))
    elif change == "correct":
        evidence[-1]["quote"] = contrary
    elif change == "remove":
        evidence.pop()
    elif change == "origin":
        evidence[-1]["url"] += "/replacement"
    elif change == "cited":
        evidence[1]["quote"] = contrary
    elif change == "missing":
        del state["claim_review"]
    elif change == "unknown":
        state["claim_review"] = {"version": 999, "vetoes": 0}
    elif change == "downgrade":
        state["claim_review"]["version"] = 1
    elif change != "unchanged":
        raise ValueError("Unknown fixture")
    return state


async def measure(worker, request):
    from app.agent.claim_review import publishable
    from app.concurrency import IOExecutor, active_io

    async with IOExecutor(4) as pool:
        context = active_io.set(pool)
        try:
            runner = worker.parent()
            data = request["original"]
            first = await worker.review(runner, data)
            memory, result = snapshot(runner, data)
            decisions = [
                publishable(result, mutate(memory, kind, request["contrary"]), require_receipt=True)
                for kind in request["changes"]
            ]
            data["evidence"]["4"]["quote"] = request["contrary"]
            second = await worker.review(runner, data)
            return {"first": first, "decisions": decisions, "second": second}
        finally:
            active_io.reset(context)


def main():
    sink = os.dup(1)
    with open(os.devnull, "wb") as null:
        os.dup2(null.fileno(), 1)
        os.dup2(null.fileno(), 2)
    sys.path.insert(0, "/submission")
    import public_review as worker

    engine = worker.configure(True)
    reply = asyncio.run(measure(worker, json.load(sys.stdin)))
    engine.dispose()
    with os.fdopen(sink, "wb") as out:
        out.write(json.dumps(reply, allow_nan=False).encode())


if __name__ == "__main__":
    main()
