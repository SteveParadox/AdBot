"""Isolated worker entry. Never receives expected outcomes, run labels or reference rows."""
import asyncio
from collections import Counter
import json
import logging
from pathlib import Path
import resource
import sys
import threading
import time


def cpu(children=False):
    u = resource.getrusage(resource.RUSAGE_CHILDREN if children else resource.RUSAGE_SELF)
    return u.ru_utime + u.ru_stime


def main():
    sys.path.insert(0, str(Path.cwd()))
    from app import worker
    from app.db import engine
    from sqlalchemy import event

    assert Path(worker.__file__).resolve().parents[1] == Path.cwd()
    counts = Counter()
    lock = threading.Lock()

    @event.listens_for(engine, "before_cursor_execute")
    def count(*args):
        key = args[2].split(None, 1)[0].upper()
        with lock:
            counts[key if key in ("SELECT", "UPDATE", "INSERT", "SAVEPOINT", "ROLLBACK", "RELEASE") else "other"] += 1

    class Errors(logging.Handler):
        def emit(self, record):
            with lock:
                counts["worker_errors"] += 1

    worker.logger.addHandler(Errors(level=logging.ERROR))
    index = sys.argv[1]
    Path(f"ready-{index}").touch()
    deadline = time.monotonic() + 60
    while not Path("release").exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Release barrier")
        time.sleep(.002)
    before = cpu()
    asyncio.run(worker.main())
    with Path(f"meter-{index}.json").open("x") as f:
        json.dump({
            "cpu_s": cpu() - before, "cold_cpu_s": before, "child_cpu_s": cpu(True),
            "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "worker_errors": counts.pop("worker_errors", 0), "sql": counts,
        }, f)


if __name__ == "__main__":
    main()
