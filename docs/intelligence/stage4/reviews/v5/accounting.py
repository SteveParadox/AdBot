"""Offline admission, size, hash and receipt checks without provider transport."""
import argparse
import asyncio
from copy import deepcopy
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys
import time


URL = "https://example.test/catalog"


def verify_assets(backend):
    from app.agent.offline_nli import ASSET_DIR, ASSETS, installed, open_asset, verify

    assert installed()
    entries = []
    for asset in ASSETS:
        for relative, expected in asset.files().items():
            filename = Path(relative).name
            with open_asset(ASSET_DIR / asset.revision / filename) as handle:
                verify(handle, expected)
            entries.append({"revision": asset.revision, "file": filename, "bytes": expected[0], "sha256": expected[1]})
    versions = {}
    for line in (backend / "requirements-semantic.txt").read_text().splitlines():
        if "==" in line:
            package, pinned = line.split("==")
            versions[package] = version(package)
            assert versions[package] == pinned
    return {
        "python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
        "files": entries, "bytes": sum(e["bytes"] for e in entries), "dependencies": versions,
    }


def advance(directory, labels, suffix=0):
    from app.security import Policy

    rows = [dict(name=name, category=label, description="", quote=f"{name} {label}",
                 href=f"{URL}/{name}" + "a" * suffix)
            for name, label in zip(("Iris", "Opal"), labels, strict=True)]
    batch = dict(rows=rows, total=2, kind="tools", filtered=False, truncated=False, busy=False, forward_enabled=0)
    directory.advance({"url": URL, "elements": [], "directory": batch}, 1, Policy(["example.test"]))


async def receipt():
    from app.agent.runner import AgentRunner
    from app.agent.directory import DirectoryCollection, directory_result

    objective = "List all writing tools."
    saved = []

    def runner_for(memory):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = memory
        runner.deadline = time.time() + 60
        state = memory.setdefault("directory", {})
        directory = DirectoryCollection("semantic:writing tools", state, objective=objective)

        async def snapshot(_):
            saved.append(deepcopy(memory))

        runner.checkpoint = snapshot
        return runner, directory

    def summarize(runner, directory):
        result = directory_result(directory.state, directory.blocker())
        return {
            "pairs": runner.memory.get("offline_semantics", {}).get("pairs"),
            "result_pairs": result["directory"].get("offline_semantics", {}).get("pairs"),
            "complete": result["verification"]["complete"],
            "predictions": [r["classification"] for r in directory.state["records"].values()],
        }

    runner, directory = runner_for({})
    advance(directory, ["Word processor", "Kitchen kettle"])
    await runner.classify_directory(directory, None)
    ordinary = summarize(runner, directory)
    first_reservation = next(s["offline_semantics"] for s in saved if s["offline_semantics"]["reserved_pairs"])
    settled = next(s for s in saved if s["offline_semantics"]["pairs"] and
                   not s["offline_semantics"]["reserved_pairs"])
    restarted, rebuilt = runner_for(deepcopy(settled))
    await restarted.classify_directory(rebuilt, None)
    return {
        "first_reserved": first_reservation["reserved_pairs"], "ordinary": ordinary,
        "resumed_after_settlement": summarize(restarted, rebuilt),
    }


def size_check():
    from app.agent.directory import DirectoryCollection, directory_result

    findings = []
    for suffix in [0, 500, 900, 1250, 1450]:
        state = {}
        directory = DirectoryCollection("semantic:soil moisture meters", state,
                                        objective="List all soil moisture meters.", max_bytes=4096)
        advance(directory, ["Soil moisture meter", "Soil moisture meter"], suffix)
        result = directory_result(state, directory.blocker())
        findings.append({
            "suffix": suffix, "reported_record_bytes": state.get("record_bytes"), "limit_bytes": 4096,
            "records_json_utf8": len(json.dumps(state["records"], separators=(",", ":")).encode()),
            "state_json_utf8": len(json.dumps(state, separators=(",", ":")).encode()),
            "complete": result["verification"]["complete"],
        })
    return findings


async def disabled_call():
    from app.agent.model import ModelClient, ModelError
    from app.agent.runner import AgentRunner
    from app.agent.structure import RecordCapture, add_capture
    from app.config import settings

    assert settings().ai_provider == "disabled"
    runner = AgentRunner.__new__(AgentRunner)
    runner.controller = None
    runner.options = {}
    runner.memory = {}
    runner.objective = "List all soil moisture meters."
    runner.model = ModelClient()
    runner.deadline = time.time() + 60
    snapshots = []
    group = {
        "label": "Tools", "kind": "row", "truncated": False, "observed_count": 2, "context": ["2 tools"],
        "records": [{"segments": [{"label": "Name", "value": name},
                                  {"label": "Description", "value": "No details available."}]}
                    for name in ("Iris", "Opal")],
    }
    capture = RecordCapture(group=1, fields=[dict(name="Name", position=1)], identity=1,
                            total_quote="2 tools", exhaustive=True)
    state = add_capture({}, group, capture, dict(url=URL), 1, max_rows=10, max_bytes=50000,
                        exhaustive=True, enumeration=True)
    runner.memory["structured_capture"] = state

    async def snapshot(_):
        snapshots.append(state["classification_calls"])

    runner.checkpoint = snapshot
    refusal = None
    try:
        await runner.classify_structured(state)
    except (ValueError, ModelError) as error:
        refusal = type(error).__name__
    return {"classification_calls": state["classification_calls"], "checkpointed": snapshots,
            "refusal": refusal, "local_pairs": runner.memory.get("offline_semantics", {}).get("pairs", 0)}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    opts = parser.parse_args()
    sys.path.insert(0, str(opts.backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="installed")
    from app.config import settings

    data = {"installation": verify_assets(opts.backend), "bytes": size_check(),
            "local": await receipt(), "provider_disabled": await disabled_call()}
    settings().offline_semantics = "disabled"
    data["both_disabled"] = await disabled_call()
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
