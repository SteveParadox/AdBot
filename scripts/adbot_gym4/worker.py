"""Container entry point. Reads only projected inputs. Never imports the evaluator."""

import asyncio
import json
import os
import resource
import secrets
import sys
import time
import traceback
from collections import Counter
from pathlib import Path


def diagnose(exc):
    allowed = {"worker.py", "components.py", "workflows.py", "browser.py"}
    return {
        "exception": type(exc).__name__,
        "adapter_lines": [
            [Path(frame.filename).name, frame.lineno]
            for frame in traceback.extract_tb(exc.__traceback__)
            if Path(frame.filename).name in allowed
        ][-3:],
    }


async def execute(requests):
    from sqlalchemy.orm import configure_mappers
    from app.db import Base, engine
    import browser
    import components
    import workflows

    Base.metadata.create_all(engine)
    configure_mappers()
    chromium, rows = browser.Chromium(), []
    async with chromium.stack:
        for item in requests:
            task, p, mode = item["task"], item["input"], item["mode"]
            metrics = Counter()
            started = time.perf_counter_ns()
            try:
                async with asyncio.timeout(40):
                    if task in browser.TASKS:
                        actual = await chromium.run(task, p, metrics)
                    elif task == "skill":
                        actual = workflows.skill(p)
                    elif task == "provider":
                        actual = await workflows.provider(p, metrics)
                    elif task in {"dataset", "reuse"}:
                        actual = getattr(workflows, task)(p, metrics)
                    else:
                        actual = await components.run(task, p, mode)
                row = {"actual": actual}
            except components.Unavailable:
                row = {"error": "unavailable"}
            except ModuleNotFoundError as exc:
                if exc.name in {"app.agent.outcomes", "app.agent.adaptation"}:
                    row = {"error": "unavailable"}
                else:
                    row = {"error": "exception", **diagnose(exc)}
            except Exception as exc:
                row = {"error": "exception", **diagnose(exc)}
            rows.append({**row, "metrics": metrics, "elapsed_us": (time.perf_counter_ns() - started) // 1000})
    engine.dispose()
    usage = [resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return {
        "rows": rows,
        "environment": {
            "python": ".".join(map(str, sys.version_info[:3])),
            "chromium": chromium.browser.version if chromium.browser else None,
            "peak_parent_kib": usage[0].ru_maxrss,
            "cpu_seconds": round(sum(u.ru_utime + u.ru_stime for u in usage), 4),
        },
    }


def main():
    sink = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    os.chdir("/tmp")
    sys.path[:0] = ["/submission", "/libs"]
    os.environ.update(
        ADBOT_DATABASE_URL="sqlite:////tmp/fixture.db",
        ADBOT_API_KEYS=secrets.token_urlsafe(40),
        ADBOT_AI_PROVIDER="disabled",
        ADBOT_AI_FALLBACK_PROVIDER="disabled",
        ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_REDIS_URL="",
        ADBOT_MEMORY_ENABLED="true",
        ADBOT_MEMORY_VECTOR_ENABLED="false",
        ADBOT_ARTIFACT_DIR="/tmp/artifacts",
    )
    try:
        response = asyncio.run(execute(json.load(sys.stdin)))
        blob = json.dumps(response, allow_nan=False).encode()
    except Exception as exc:
        blob = json.dumps({"worker_error": diagnose(exc)}).encode()
    with os.fdopen(sink, "wb") as pipe:
        pipe.write(blob)


if __name__ == "__main__":
    main()
