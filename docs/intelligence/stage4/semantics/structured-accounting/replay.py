"""Replay structured classification at one local Git revision, with no hosted inference."""
import asyncio
import io
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tarfile
import tempfile
import time
from unittest.mock import AsyncMock


async def exercise():
    from app.agent.model import ModelClient, ModelError
    from app.agent.offline_nli import installed
    from app.config import settings
    from test_structured_categories import OBJECTIVE, OTHER, PURPOSE, fallback

    if not installed():
        raise RuntimeError("This comparison requires the explicitly installed offline semantic bundle")
    cfg = settings()
    results = []
    for panel, offline, exhaustive in (
        ("insufficient", "disabled", True), ("insufficient", "installed", True),
        ("insufficient", "disabled", False), ("aligned", "disabled", True), ("aligned", "installed", True),
        ("disagreement", "installed", True),
    ):
        aligned = panel != "insufficient"
        mode = "local" if aligned else "disabled"
        cfg.ai_provider, cfg.offline_semantics = mode, offline
        second = PURPOSE if panel == "aligned" else OTHER
        runner = fallback(
            OBJECTIVE if exhaustive else "List tidal gauges.", enumeration=True,
            descriptions=(PURPOSE, second) if aligned else ("No details available.", "Icepack is not a tidal gauge."),
            labels=("Tidal gauge", "Tidal gauge") if aligned else None,
        )
        runner.deadline = time.time() + 90
        runner.model = ModelClient()
        if aligned:
            # This arm checks routing to a local classifier with generation
            # configured. A generative call here would invalidate the run.
            runner.model.request = AsyncMock(side_effect=AssertionError("Unexpected request"))
        state = runner.memory["structured_capture"]
        state["classification_calls"] = 1
        runner.memory["enumeration_classification_calls"] = 3
        counts = []

        async def checkpoint(_):
            counts.append([state["classification_calls"], runner.memory["enumeration_classification_calls"]])

        runner.checkpoint = checkpoint
        start = time.perf_counter()
        attempts = []
        for _ in range(2):
            try:
                await runner.classify_structured(state)
                outcome = "returned"
            except (ValueError, ModelError) as exc:
                if str(exc) not in {
                    "AI provider is disabled", "Some records could not be classified against the requested entity",
                }:
                    raise
                outcome = type(exc).__name__ + " " + str(exc)
            attempts.append({"outcome": outcome, "capture_calls": state["classification_calls"],
                             "job_calls": runner.memory["enumeration_classification_calls"],
                             "rows": {k: v["classification"] for k, v in state["records"].items()}})
        results.append({"generation": mode, "offline": offline, "exhaustive": exhaustive,
                        "panel": panel,
                        "attempts": attempts, "checkpoints": counts, "model_usage": runner.model.usage_totals,
                        "local_usage": runner.memory.get("offline_semantics"),
                        "wall_ms": round(1000 * (time.perf_counter() - start), 2)})
    return results


def main(revision):
    revision = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options",
                                        revision + "^{commit}"], text=True).strip()
    tree = subprocess.check_output(["git", "archive", revision, "backend"])
    for name in list(os.environ):
        if name.startswith("ADBOT_"):
            del os.environ[name]
    with tempfile.TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(tree)) as bundle:
            bundle.extractall(folder, filter="data")
        backend = Path(folder) / "backend"
        os.chdir(backend)
        sys.path[:0] = [str(backend), str(backend / "tests")]
        os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                          ADBOT_DATABASE_URL="sqlite:///:memory:", ADBOT_AI_PROVIDER="disabled",
                          ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled")
        arms = asyncio.run(exercise())
        print(json.dumps({"revision": revision, "python": sys.version.split()[0], "arms": arms,
                          "process_peak_rss_linux_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
