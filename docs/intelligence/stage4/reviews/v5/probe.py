"""Offline observations only. No hosted model, browser or site access."""

import argparse
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

HERE = Path(__file__).resolve().parent
FILE = HERE / "cases.tsv"
DIGEST = "11280c61f88fb96e023ce94d075b6abce2912cda63b75c37676ee125097302b6"


class Site:
    def check(self, url):
        assert url.startswith("https://example.test/")
        return url


async def checkpoint(controller):
    return None


async def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("--no-inference", action="store_true")
    options = parser.parse_args()
    sys.path.insert(0, str(options.backend.resolve()))
    os.environ["ADBOT_ENVIRONMENT"] = "development"
    os.environ["ADBOT_API_KEYS"] = os.urandom(32).hex()
    os.environ["ADBOT_DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
    os.environ["ADBOT_AI_PROVIDER"] = "disabled"
    os.environ["ADBOT_OFFLINE_SEMANTICS"] = "disabled" if options.no_inference else "installed"
    from app.agent.directory import DirectoryCollection, directory_result
    from app.agent.offline_nli import installed
    from app.agent.routing import directory_intent
    from app.agent.runner import AgentRunner
    from app.config import settings

    assert settings().ai_provider == "disabled"
    assert options.no_inference or installed()
    assert hashlib.sha256(FILE.read_bytes()).hexdigest() == DIGEST
    with FILE.open() as handle:
        cases = list(csv.DictReader(handle, delimiter="\t"))
    outcomes, ledgers = [], []
    start = time.monotonic()
    for group in dict.fromkeys(case["group"] for case in cases):
        rows = []
        for i, case in enumerate(cases):
            if case["group"] == group:
                objective = "List all " + case["subject"] + "."
                label, text = case["label"], case["description"]
                rows.append(dict(name="Iris", category=label, description=text, quote=f"Iris {label} {text}".rstrip(),
                                 href=f"https://example.test/items/{i}"))
        state = {}
        route = directory_intent(objective, {})
        assert route
        collector = DirectoryCollection(route, state, objective=objective)
        batch = {"rows": rows, "total": len(rows), "kind": "tools", "filtered": False, "truncated": False,
                 "busy": False, "forward_enabled": 0}
        observation = {"url": "https://example.test/tools", "elements": [], "directory": batch}
        collector.advance(observation, 1, Site())
        runner = AgentRunner.__new__(AgentRunner)
        runner.checkpoint = checkpoint
        runner.memory = {}
        runner.deadline = time.time() + 120
        await runner.classify_directory(collector, None)
        result = directory_result(state, collector.blocker())
        assert result["directory"]["unique_records"] == len(rows)
        ledgers.append({"group": group, "complete": result["verification"]["complete"], **runner.memory})
        for entry in state["records"].values():
            index = int(entry["source_url"].split("/")[-1])
            prediction = {"excluded": "nonmatch"}.get(entry["classification"], entry["classification"])
            outcomes.append(dict(index=index, prediction=prediction, method=entry["method"]))
    assert sorted(row["index"] for row in outcomes) == list(range(len(cases)))
    for row in outcomes:
        row["answer"] = cases[row["index"]]["answer"]
    print(json.dumps({"runtime_s": round(time.monotonic() - start, 3),
                      "peak_rss_linux_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "groups": ledgers, "items": outcomes}, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
