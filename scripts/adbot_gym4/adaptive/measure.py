"""Measure one trusted local command without persisting its argv, output, environment or input.

Example from the checkout root: python -m scripts.adbot_gym4.adaptive.measure --out
/tmp/public.jsonl --name harness -- python -m pytest -q scripts/adbot_gym4/adaptive/tests
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import resource
import subprocess
import sys
import time


def run(name, cmd, out):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,48}", name) or not cmd:
        raise ValueError("Supply a short experiment name and local command")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    start = time.monotonic()
    result = subprocess.run(cmd)
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    # Linux reports the largest child high-water mark, not aggregate memory.
    entry = dict(slug=name, sha=sha, at=at, rc=result.returncode, elapsed_s=round(time.monotonic()-start, 3),
                 max_rss_kib=usage.ru_maxrss, user_s=round(usage.ru_utime, 3), system_s=round(usage.ru_stime, 3))
    with out.open("a") as dest:
        print(json.dumps(entry), file=dest)
    return result.returncode


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("Linux process accounting is required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    sys.exit(run(args.name, args.command[1:] if args.command[:1] == ["--"] else args.command, args.out))
