"""Read-only Chromium publication checks using the sibling factual-repeat driver."""

import argparse
import asyncio
import hashlib
import json
import sys
import traceback
from pathlib import Path

from more_tables import generated
from qualifiers import brief, drafts, periods, qualified
from table_cases import inputs, page


def context(row):
    from app.db import AgentStep, AgentTask, Session

    columns = (
        "quote",
        "heading",
        "row",
        "table_label",
        "table_value",
        "table_owner",
        "table_header",
        "record_subject",
        "source_title",
    )
    with Session() as db:
        steps = [db.get(AgentStep, s["id"]) for s in row["steps"]]
        assert steps and len({s.job_id for s in steps}) == 1
        task = db.get(AgentTask, steps[0].job_id)
        for result, step in zip(row["steps"], steps, strict=True):
            result["cells"] = [
                {k: v.get(k) for k in columns if k in v}
                for v in step.observation.get("research_chunks", [])
            ]
        lookup = {r["id"]: r for r in task.memory.get("evidence", [])}
        from app.agent.planning import _source_digest

        receipts = (task.memory.get("planning") or {}).get("observation_receipts", {})
        row["checkpoint_bindings"] = [
            {"id": key, "matches_observation": key in lookup and _source_digest(lookup[key]) == digest}
            for key, digest in receipts.items()
        ]
        for e in row["evidence"]:
            saved = lookup[e["id"]]
            assert e["quote"] == saved["quote"]
            e.update({k: saved[k] for k in columns if k in saved})
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("keys", nargs="*")
    parser.add_argument(
        "--driver", type=Path, default=Path(__file__).resolve().parent.parent / "factual-repeat"
    )
    generators = {
        "tables": inputs,
        "more": generated,
        "qualifiers": qualified,
        "drafts": drafts,
        "periods": periods,
        "brief": brief,
    }
    group = parser.add_mutually_exclusive_group()
    parser.set_defaults(panel="tables")
    for name in generators:
        group.add_argument("--" + name, dest="panel", action="store_const", const=name)
    args = parser.parse_args()
    driver = args.driver.resolve()
    assert (driver / "real_browser.py").is_file()
    sys.path.insert(0, str(driver))
    import real_browser

    real_browser.page = page
    backend = args.backend.resolve()
    home = Path(__file__).resolve().parent
    source = home / (args.panel + ".expected.json")
    cases = json.loads(source.read_text())
    assert cases == list(generators[args.panel]()) and len({c["key"] for c in cases}) == len(cases)
    if args.keys:
        cases = [case for case in cases if case["key"] in args.keys]
        assert cases and set(args.keys) == {c["key"] for c in cases}
    print("Frozen", hashlib.sha256(source.read_bytes()).hexdigest(), flush=True)
    out = args.destination.resolve()
    assert out != home
    out.mkdir(parents=True, exist_ok=True)
    with (out / "tables.raw.jsonl").open("x") as stream, real_browser.setup(backend, out) as client:

        async def run():
            bad = False
            for case in cases:
                try:
                    r = context(await real_browser.execute(case, client))
                    r["decision"] = (
                        "match"
                        if r["complete"] == case["expect"]
                        else "false_complete"
                        if r["complete"]
                        else "missed_positive"
                    )
                    r["failed_checks"] = [k for k, v in r["check"].items() if not v]
                except Exception as exc:
                    traceback.print_exc()
                    r = dict(
                        key=case["key"], decision="error", error=type(exc).__name__, failed_checks=[]
                    )
                bad |= r["decision"] != "match" or bool(r["failed_checks"])
                print(r["key"], r["decision"], r.get("outcome"), r["failed_checks"], flush=True)
                stream.write(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n")
                stream.flush()
            return int(bad)

        return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
