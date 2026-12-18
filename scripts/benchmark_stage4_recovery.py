"""Evaluate bounded render recovery in a disposable workspace using only loopback."""
import argparse
import asyncio
import hashlib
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
    parser.add_argument("--mode", choices=["inspect", "baseline", "full", "contrast", "capacity", "tokens"], required=True)
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.panel.read_bytes()
    panel = json.loads(raw)
    started = time.perf_counter()
    with args.out.open("x") as log, tempfile.TemporaryDirectory(prefix="adbot-recovery-") as folder:
        config = configure(args.tree.resolve(), Path(folder))
        config.update(models="simulated", tokenizer="ceiling of UTF-8 JSON bytes divided by four",
                      browser="Chromium over loopback HTTP", real_calls=0, paid_calls=0)
        from app.main import app
        from fastapi.testclient import TestClient
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "tests"))
        from recovery_transfer_probe import evaluate

        def emit(item):
            print(json.dumps(item, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
                  file=log, flush=True)

        emit(dict(suite="origin-contrast-v1" if args.mode in {"contrast", "capacity"} else "status-refresh-v1", mode=args.mode,
                  panel_sha256=hashlib.sha256(raw).hexdigest(), environment=config))
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + os.environ["ADBOT_API_KEYS"]})
            asyncio.run(evaluate(client, panel, args.mode, emit))
        emit(dict(peak_rss_os_units=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  elapsed_ms=round((time.perf_counter() - started) * 1000, 3)))


if __name__ == "__main__":
    main()
