"""Measure one frozen provider run from the selected backend working directory."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    start = time.perf_counter()
    subprocess.run([
        sys.executable, "-m", "testsupport.provider_contracts", "--repeat", "5", "--out", str(out),
    ], check=True)
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    profile = {
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "max_rss_kib": usage.ru_maxrss,
        "user_seconds": round(usage.ru_utime, 3),
        "system_seconds": round(usage.ru_stime, 3),
        "wall_seconds": round(time.perf_counter() - start, 3),
    }
    out.with_suffix(".profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    print(json.dumps(profile))


if __name__ == "__main__":
    main()
