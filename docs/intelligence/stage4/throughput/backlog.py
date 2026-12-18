"""Cost of one independent claim behind a blocked prefix of the SQL queue."""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
import resource
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time


def one(mode, size):
    from sqlalchemy import select, event, insert
    from app.db import AutomationControl, AutomationEvent, Lease, Job, Website, engine, transaction
    from app.jobs import claim, heartbeat
    from app.config import settings

    settings().max_concurrent_agents = 1
    slots = 1 if mode == "browser" else 2
    blocked = ["*.locked.invalid", "extra.invalid"] if mode == "multi" else ["feed.locked.invalid"]
    kind = "agent" if mode == "agent" else "crawl"
    start = time.time() - 10
    specs = (["anchor.locked.invalid"], blocked, ["free.invalid"])
    with transaction() as s:
        for table in (AutomationEvent, Lease, Job, Website, AutomationControl):
            s.execute(table.__table__.delete())
        s.add(AutomationControl(id=1, policy={"concurrency": slots}))
        sites = [Website(owner="synthetic", name=f"test-{index}", allowed_domains=domains,
                         base_url=f"https://{domains[0].removeprefix('*.')}/", configuration={})
                 for index, domains in enumerate(specs)]
        s.add_all(sites)
        s.flush()

        def job(index, n, task):
            return dict(owner="synthetic", id=f"task-{n}", job_type=task, website_id=sites[index].id,
                        snapshot={"allowed_domains": specs[index]}, created_at=start + n / 1000)

        s.execute(insert(Job), [job(0, 0, kind)])
    holder = claim()
    assert holder[0] == "task-0"
    with transaction() as s:
        rows = [job(1, i, kind) for i in range(1, size + 1)]
        s.execute(insert(Job), [*rows, job(2, size + 1, "crawl")])

    counts = Counter()

    def count(*args):
        counts[args[2].split(None, 1)[0].upper()] += 1

    event.listen(engine, "before_cursor_execute", count)
    wall, cpu = time.perf_counter(), time.process_time()
    try:
        result = claim()
    finally:
        elapsed, occupied = time.perf_counter() - wall, time.process_time() - cpu
        event.remove(engine, "before_cursor_execute", count)
    renewed = heartbeat(*holder)
    with transaction() as s:
        running = {j.id for j in s.scalars(select(Job).where(Job.status == "running"))}
        claimed = {row.name for row in s.scalars(select(Lease)) if row.expires_at > time.time()}
        queued = len(s.scalars(select(Job.id).where(Job.status == "queued")).all())
    selected = None if slots == 1 else f"task-{size + 1}"
    expected = {"slot:0", "domain:locked.invalid"}
    if mode == "agent":
        expected.add("agent-slot:0")
    if selected:
        expected.update({"slot:1", "domain:free.invalid"})
    checks = {
        "selection": (result[0] if result else None) == selected,
        "leases": claimed == expected, "renewed": renewed,
        "delivery": running == ({holder[0], selected} if selected else {holder[0]}),
        "backlog": queued == size + int(slots == 1)}
    return dict(mode=mode, n=size, checks=checks, elapsed_s=elapsed, cpu_s=occupied, sql=counts)


def worker():
    sys.path.insert(0, str(Path.cwd()))
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled",
                      ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
                      ADBOT_DATABASE_URL="sqlite:///queue.db", ADBOT_REDIS_URL="",
                      ADBOT_MAX_BROWSER_SESSIONS="2", ADBOT_MAX_CONCURRENCY="2")
    from app.db import Base, engine

    Base.metadata.create_all(engine)
    readings = [one(mode, n) for mode in ("domain", "multi", "agent", "browser") for n in (0, 55, 250, 900)]
    engine.dispose()
    print(json.dumps(dict(readings=readings, max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


def experiment(args):
    from run import git, ENVIRONMENT

    with args.output.open("x") as f:
        for revision in args.revisions:
            sha = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
            archive = git("archive", f"{sha}:backend", "app")
            with tempfile.TemporaryDirectory() as root:
                with tarfile.open(fileobj=io.BytesIO(archive)) as members:
                    members.extractall(root, filter="data")
                output = subprocess.run(
                    [sys.executable, "-IB", Path(__file__).resolve(), "--worker"], text=True, capture_output=True,
                    env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ}, cwd=root, check=True)
            print(json.dumps(dict(sha=sha, **json.loads(output.stdout))), file=f, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        cli = argparse.ArgumentParser()
        cli.add_argument("output", type=Path)
        cli.add_argument("revisions", nargs="+")
        experiment(cli.parse_args())
