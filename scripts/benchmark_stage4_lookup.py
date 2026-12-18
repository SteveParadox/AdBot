#!/usr/bin/env python3
"""Measure memory-assisted selection of published fields in a disposable workspace."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
import time

from benchmark_stage4_memory import configure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=1)
    args = parser.parse_args()
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="adbot-lookup-probe-") as directory:
        config = configure(args.tree.resolve(), Path(directory))
        config.update(models="simulated", tokenizer="ceiling of UTF-8 JSON bytes divided by four",
                      browser="Chromium with local page interception", real_calls=0, paid_calls=0)
        from app.main import app
        from fastapi.testclient import TestClient

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "tests"))
        from field_transfer_probe import evaluate

        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
            rows = asyncio.run(evaluate(client, repeats=args.repeats))
        print(json.dumps({"suite": "stage4-field-selection-v1", "environment": config, "attempts": rows,
                          "peak_rss_os_units": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          "elapsed_ms": round((time.perf_counter() - started) * 1000, 3)}, indent=2))


if __name__ == "__main__":
    main()
