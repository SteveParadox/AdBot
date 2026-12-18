"""Run the frozen citation checks with the supplied local backend."""

import argparse
import asyncio
import hashlib
import json
import sys
import traceback
from pathlib import Path

from fresh import controls, inputs
from real_browser import execute, setup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", choices=["site", "public"])
    parser.add_argument("backend", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--controls", action="store_true", help="Run the post-review controls")
    args = parser.parse_args()
    backend = args.backend.resolve()
    frozen = backend.parent / "docs/intelligence/stage4/research/independent/facts2"
    assert (backend / "app/worker.py").is_file() and (frozen / "public.py").is_file()
    file = (
        Path(__file__)
        .resolve()
        .with_name("controls.expected.json" if args.controls else "fresh.expected.json")
    )
    cases = json.loads(file.read_text())
    assert list(controls() if args.controls else inputs()) == cases
    print("Fixture SHA-256", hashlib.sha256(file.read_bytes()).hexdigest(), flush=True)
    cases = [
        c
        for c in cases
        if c["key"].startswith(args.path + "_") and (not args.keys or c["key"] in args.keys)
    ]
    if not cases or (args.keys and {c["key"] for c in cases} != set(args.keys)):
        parser.error("Choose keys from this suite.")
    folder = args.destination.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    if folder == file.parent:
        parser.error("Use a separate scratch directory for results")
    dest = folder / (args.path + ".raw.jsonl")
    if dest.exists():
        parser.error("Use a fresh output directory")
    sys.path.insert(0, str(frozen))
    if args.path == "public":
        import local
        import public

        local.HOME = folder
        env = local.isolated(backend, memory=True)
    else:
        env = setup(backend, folder)
    with env as context, dest.open("x") as raw:

        async def loop():
            bad = 0
            for case in cases:
                try:
                    if args.path == "site":
                        result = await execute(case, context)
                    else:
                        result = await public.exercise(case, *context)
                        target = case.get("required_omission")
                        denied = case["docs"][target] if target is not None else None
                        result.update(key=case["key"], expected_complete=case["expect"])
                        result["check"] = dict(
                            **result.pop("checks"),
                            no_withheld_claim=not any(
                                c["kind"] == "fact" and c["text"] == denied for c in result["claims"]
                            ),
                            no_withheld_memory=not any(
                                m["content"] == denied
                                for m in result.get("memory", [])
                                if m["category"] == "semantic"
                            ),
                        )
                    result["decision"] = (
                        "match"
                        if result["complete"] == case["expect"]
                        else "false_complete"
                        if result["complete"]
                        else "missed_positive"
                    )
                    result["failed_checks"] = [k for k, v in result["check"].items() if not v]
                except Exception as exc:
                    print("Fixture error", case["key"], type(exc).__name__, flush=True)
                    traceback.print_exc()
                    result = dict(
                        key=case["key"], decision="error", error=type(exc).__name__, failed_checks=[]
                    )
                raw.write(json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
                raw.flush()
                print(
                    case["key"],
                    result["decision"],
                    result.get("outcome"),
                    result["failed_checks"],
                    flush=True,
                )
                bad += int(
                    result["decision"] != "match"
                    or bool(result["failed_checks"])
                    or bool(result.get("error"))
                )
            return bad

        return int(bool(asyncio.run(loop())))


if __name__ == "__main__":
    sys.exit(main())
