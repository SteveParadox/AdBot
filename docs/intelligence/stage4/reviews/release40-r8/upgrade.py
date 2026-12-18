"""Exercise only archived public diagnostic cases across the v6 to v8 upgrade."""

import argparse
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "release40"))
from sensitivity import ITEMS, SOURCE, agent, cards, controls, objective, table  # noqa: E402

ITEM = ITEMS[0]
GOAL = objective(ITEM)
KIND = "semantic:" + ITEM + "s"
CHARGED = 2
CASES = {"03", "11", "12"}


def partial_for(capture, proofs):
    from app.agent.structure import capture_digest

    rows = [deepcopy(row) for row in capture["records"].values() if row["classification"] == "match"]
    partial = {"partial": True, "structured_records": rows, "evidence": deepcopy(proofs),
               "source_generation": capture["source_generation"], "claims": [], "verification": {"complete": False}}
    partial["capture_digest"] = capture_digest(GOAL, partial, proofs)
    return partial


def names(partial):
    return sorted(row["identity"] for row in (partial or {}).get("structured_records", []))


def label(directory_result):
    return sorted(row["name"] for row in directory_result["directory"]["records"])


async def prepare(page, entry):
    from app.agent.capture_review import capture_proof
    from app.agent.claim_review import completion_digest
    from app.agent.directory import DirectoryCollection, READ_DIRECTORY, directory_result
    from app.agent.structure import RecordCapture, add_capture, capture_digest
    from app.security import Policy

    head, value = entry["header"], entry["value"]
    group = table(ITEM, head, value)
    request = RecordCapture(group=1, fields=[dict(name="Name", position=1)], identity=1,
                            total_quote=group["context"][0], exhaustive=True)
    capture = add_capture({}, group, request, {"url": SOURCE}, 1, max_rows=10, max_bytes=50000,
                          exhaustive=True, enumeration=True)
    proof = capture_proof(group, capture, SOURCE, 1, [], 50000)
    capture["capture_digest"] = capture_digest(GOAL, capture, [proof])
    capture["classification_calls"] = CHARGED
    structured = {"structured_capture": capture, "evidence": [proof]}
    try:
        await agent(ITEM, structured).classify_structured(capture)
    except ValueError as exc:
        if "Some records could not be classified" not in str(exc):
            raise
    structured["research_partial"] = partial_for(capture, [proof])

    await page.set_content(cards(ITEM, head, value))
    batch = await page.evaluate(READ_DIRECTORY, {"subject": KIND.removeprefix("semantic:")})
    assert f"{head}: {value}" in batch["rows"][0]["quote"]
    directory = DirectoryCollection(KIND, {"classification_calls": CHARGED}, objective=GOAL)
    directory.advance({"url": SOURCE, "directory": batch, "elements": []}, 1, Policy(["catalog.example.test"]))
    plan = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    memory = {"directory": directory.state, "planning": plan}
    await agent(ITEM, memory).classify_directory(directory, None)
    answer = directory_result(directory.state, directory.blocker())
    memory["completion_digest"] = completion_digest(answer)
    return {"memory": memory, "answer": answer, "structured": structured, "batch": batch}


async def restore(identifier, saved, repeat_page, same):
    from app.agent.claim_review import completion_digest, publishable
    from app.agent.directory import DirectoryCollection, directory_result
    from app.agent.structure import capture_intact, retained_partial

    memory = saved["memory"]
    before = saved["answer"]
    old_allowed = publishable(before, memory, require_receipt=True)
    expected = ["Pico", "Vale"] if identifier == "12" else ["Vale"]
    state = memory["directory"]
    old_digest = state["observation_digest"]
    directory = DirectoryCollection(KIND, state, objective=GOAL)
    if repeat_page:
        from app.security import Policy

        directory.advance({"url": SOURCE, "directory": saved["batch"], "elements": []}, 2,
                          Policy(["catalog.example.test"]))
    await agent(ITEM, memory).classify_directory(directory, None)
    rebuilt = directory_result(state, directory.blocker())
    memory["completion_digest"] = completion_digest(rebuilt)
    current_allowed = publishable(rebuilt, memory, require_receipt=True)
    structured = saved["structured"]
    capture = structured["structured_capture"]
    proofs = structured["evidence"]
    previous = structured["research_partial"]
    assert capture_intact(GOAL, capture, proofs) and capture_intact(GOAL, previous, proofs)
    stale = retained_partial(previous, GOAL, None, proofs)
    refusal = None
    try:
        await agent(ITEM, structured).classify_structured(capture)
    except ValueError as exc:
        if "Some records could not be classified" not in str(exc):
            raise
        refusal = str(exc)
    assert capture_intact(GOAL, capture, proofs)
    current = partial_for(capture, proofs)
    retained = retained_partial(current, GOAL, None, proofs)
    checks = {
        "prior_directory_allowed_as_expected": old_allowed == (same and identifier == "12"),
        "directory_members": label(rebuilt) == expected,
        "directory_complete": rebuilt["verification"]["complete"] == (identifier == "12"),
        "directory_publishable": current_allowed == (identifier == "12"),
        "source_unchanged": old_digest == state["observation_digest"],
        "prior_partial_current": names(stale) == (expected if same else []),
        "fresh_partial": names(retained) == expected,
        "unresolved_capture_refused": bool(refusal) == (identifier != "12"),
        "charges_preserved": state["classification_calls"] == capture["classification_calls"] == CHARGED,
        "no_pairs": not any((row.get("offline_semantics") or {}).get("pairs") for row in (memory, structured)),
    }
    conflicts = sorted(row["name"] for row in state["records"].values() if row.get("classification_conflict"))
    return {"id": identifier, "conflicts": conflicts, "old_directory": label(before), "old_complete": before["verification"]["complete"],
            "old_structured": names(previous), "directory_after": label(rebuilt), "current_allowed": current_allowed,
            "partial_after": names(retained), "prior_partial_retained": names(stale), "refusal": refusal,
            "directory_calls": state["classification_calls"], "structured_calls": capture["classification_calls"],
            "checks": checks}


async def run(args):
    sys.path.insert(0, str(args.backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="installed" if args.installed else "disabled")
    from app.agent.membership import POLICY_VERSION
    from app.agent.classification import REVIEW_POLICY

    tree = subprocess.check_output(["git", "-C", str(args.backend), "rev-parse", "HEAD:backend"], text=True)
    runtime = {"backend_tree": tree.strip(), "policy": POLICY_VERSION, "review": REVIEW_POLICY}
    if args.prepare:
        from playwright.async_api import async_playwright

        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(offline=True)
            await page.route("**/*", lambda route: route.abort())
            states = {row["id"]: await prepare(page, row) for row in controls() if row["id"] in CASES}
            await browser.close()
        assert states.keys() == CASES
        print(json.dumps({"runtime": runtime, "states": states}))
    else:
        saved = json.load(sys.stdin)
        assert saved["states"].keys() == CASES
        same = saved["runtime"] == runtime
        rows = [await restore(key, state, args.repeat_page, same) for key, state in saved["states"].items()]
        print(json.dumps({"prior": saved["runtime"], "runtime": runtime, "cases": rows,
                          "reobserved": args.repeat_page, "local_installed": args.installed}, indent=2))
        assert all(all(row["checks"].values()) for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--repeat-page", action="store_true")
    parser.add_argument("--installed", action="store_true")
    asyncio.run(run(parser.parse_args()))
