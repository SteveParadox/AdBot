"""Run original reviewer fixtures sequentially with one disposable DB per revision."""
import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

import approval
import pause
import replay


async def run():
    start = time.perf_counter()
    # All helper modules use the same named application components. Share only
    # lab module symbols initialized against this revision and temporary DB.
    for field in ("transaction", "settings", "engine", "Job", "Lease", "AgentTask", "AgentRunner", "jobs",
                  "AutomationControl", "AutomationEvent", "Verification", "TaskInput", "review", "worker",
                  "Claim", "Decision", "select", "update", "uid", "Website"):
        setattr(approval, field, getattr(replay, field))
    results = await replay.run_other("worker")
    results.update(await approval.run_other("approval"))
    results["pause"] = await pause.run()
    results["fixture_wall_seconds"] = time.perf_counter()-start
    return results


def digest(mod):
    return hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()


if __name__ == "__main__":
    tree, commit, db = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
    assert db in {"sqlite", "postgres"}
    result = dict(checkout=tree.name, commit=commit, database=db, python=platform.python_version(), providers=0,
                  browser_actions=0, harnesses={m.__name__: digest(m) for m in (replay, approval, pause)})
    result["test_type"] = "SQLite or disposable PostgreSQL, mocked browser, synthetic verifier, production worker"
    with tempfile.TemporaryDirectory(prefix="publication-") as tmpdir:
        tmp = Path(tmpdir)
        (tmp/"run").mkdir()
        with contextlib.chdir(tmp/"run"), replay.database_url(db, tmp) as url:
            result["schema"] = replay.bootstrap(tree, tmp, url)
            try:
                result.update(asyncio.run(run()))
            finally:
                replay.engine.dispose()
    output = Path(__file__).resolve().parent / (commit[:8]+"-paired-"+db+".json")
    output.write_text(json.dumps(result, indent=2)+"\n")
    print(output, result["fixture_wall_seconds"])
    for key, group in (("worker", result["worker"]), ("approval", [result["approval_cancel"],result["consume_cancel"]]),
                       ("pause",result["pause"])):
        print(key, sum(row["passed"] for row in group),len(group),
              [row.get("case",key) for row in group if not row["passed"]])
