"""Offline worker supervisor. Sample this PID namespace even without Docker cgroup delegation."""

import json
import os
import selectors
import subprocess
import sys
import time
from pathlib import Path


def sample():
    rss = threads = 0
    for path in Path("/proc").glob("[0-9]*/status"):
        try:
            text = path.read_text()
        except FileNotFoundError:
            continue
        for line in text.splitlines():
            if line.startswith("VmRSS:"):
                rss += int(line.split()[1])
            elif line.startswith("Threads:"):
                threads += int(line.split()[1])
    return rss, threads


def main():
    limits = json.loads(sys.argv[1])
    cpus = sorted(os.sched_getaffinity(0))[: limits["cpus"]]
    os.sched_setaffinity(0, cpus)
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", "/submission/worker.py"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    start = time.monotonic()
    peak_rss = peak_threads = 0
    result = bytearray()
    with selectors.DefaultSelector() as sel:
        sel.register(child.stdout, selectors.EVENT_READ)
        while True:
            rss, threads = sample()
            peak_rss = max(peak_rss, rss)
            peak_threads = max(peak_threads, threads)
            if (
                threads > limits["pids"]
                or rss > limits["memory_mib"] * 1024
                or len(result) > limits["reply_bytes"]
                or time.monotonic() - start > limits["seconds"]
            ):
                child.kill()
                raise SystemExit(121)
            if sel.select(0.10):
                part = os.read(child.stdout.fileno(), 65536)
                if not part:
                    break
                result.extend(part)
    if child.wait(timeout=5):
        raise SystemExit(122)
    metrics = {
        "peak_sampled_rss_kib": peak_rss,
        "peak_sampled_threads": peak_threads,
        "wall_seconds": round(time.monotonic() - start, 4),
        "cpu_affinity": len(cpus),
    }
    # Preserve the raw bytes for strict decoding by the independent host.
    sys.stdout.buffer.write(b'{"supervisor":' + json.dumps(metrics).encode() + b',"worker":' + bytes(result) + b"}")


if __name__ == "__main__":
    main()
