"""An isolated worker test. Use the preinstalled image. No ports or host networking."""
import argparse
from contextlib import contextmanager
import io
import json
import logging
import os
from pathlib import Path
import secrets
from types import SimpleNamespace
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent


def docker(*args):
    return subprocess.check_output(["docker", "--host=unix:///var/run/docker.sock", *args],
                                   timeout=45, text=True).strip()


@contextmanager
def local_server(directory, image):
    from redis import Redis
    from redis.exceptions import RedisError

    live = docker("run", "--rm", "--pull=never", "-d", "--network=none",
                  "--cap-drop=ALL", "--security-opt=no-new-privileges:true", "--read-only",
                  "--user", f"{os.getuid()}:{os.getgid()}", "--pids-limit=32", "--memory=96m",
                  "--tmpfs=/data:rw,nosuid,nodev,noexec,size=8m", "--mount",
                  f"type=bind,source={directory},target=/socket", "--entrypoint=redis-server",
                  image, "--port", "0", "--unixsocket", "/socket/queue", "--unixsocketperm", "600",
                  "--save", "", "--appendonly", "no")
    try:
        url = "unix://" + str(Path(directory) / "queue")
        with Redis.from_url(url, socket_timeout=2) as connection:
            for _ in range(100):
                try:
                    if connection.ping():
                        break
                except RedisError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError("Private Redis socket unavailable")
            yield url, connection
    finally:
        docker("stop", "-t", "3", live)
        for _ in range(20):
            if live not in docker("ps", "-aq", "--no-trunc", "--filter", f"id={live}").splitlines():
                break
            time.sleep(.05)
        else:
            raise RuntimeError("Disposable Redis container did not exit")


@contextmanager
def roles(connection):
    """Keep only aggregate counts from this disposable socket server."""
    stop = threading.Event()
    stats = {"samples": 0, "errors": 0}
    readers, publishers = set(), set()

    def observe():
        from redis.exceptions import RedisError

        while not stop.wait(.025):
            try:
                clients = connection.client_list()
            except RedisError:
                stats["errors"] += 1
                continue
            stats["samples"] += 1
            for item in clients:
                if item["cmd"] == "blpop":
                    readers.add(item["id"])
                if item["cmd"] == "set":
                    publishers.add(item["id"])

    thread = threading.Thread(target=observe)
    thread.start()
    try:
        yield stats
    finally:
        stop.set()
        thread.join()
        stats.update(readers=len(readers), publishers=len(publishers), shared=len(readers & publishers))


def worker(url):
    sys.path[:0] = [str(Path.cwd()), str(HERE)]
    from fixtures import seed
    from probe import load, inspect
    from redis import Redis

    logging.disable(logging.CRITICAL)
    keys = [secrets.token_urlsafe(32) for _ in range(2)]
    os.environ.update(
        ADBOT_API_KEYS=",".join(keys), ADBOT_DATABASE_URL="sqlite:///jobs.db", ADBOT_REDIS_URL="",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_MEMORY_ENABLED="false", ADBOT_AGENT_MEMORY_ENABLED="false", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "out"), ADBOT_MAX_CONCURRENCY="2", ADBOT_MAX_BROWSER_SESSIONS="2",
        ADBOT_PRIORITY_AGING_SECONDS="300", ADBOT_MAX_IO_THREADS="4")
    from fastapi.testclient import TestClient
    from app.db import Base, engine
    from app.main import app

    def server():
        stats = connection.info()
        completion = connection.info("commandstats").get("cmdstat_blpop", {}).get("calls", 0)
        return {"blocked": stats["blocked_clients"], "connections": stats["total_connections_received"],
                "blpop": completion, "waiting": connection.llen("adbot:wakeup")}

    Base.metadata.create_all(engine)
    with TestClient(app) as client, Redis.from_url(url, socket_timeout=3) as connection:
        jobs = seed(client, keys, "burst", 0)
        before = server()
        os.environ["ADBOT_REDIS_URL"] = url
        try:
            with roles(connection) as counts:
                start, costs = load(1, len(jobs))
        finally:
            os.environ["ADBOT_REDIS_URL"] = ""
        after = server()
        result = inspect(client, keys, SimpleNamespace(reads=[], other=0, blocked=0), jobs, start, {})
    engine.dispose()
    encoded = json.dumps(dict(costs=costs, before=before, after=after, roles=counts, **result), allow_nan=False)
    assert not any(k in encoded for k in keys)
    print(encoded)


def run(args):
    from grade import assess
    from run import CANDIDATE, ENVIRONMENT, git

    image = docker("image", "inspect", "--format={{.Id}}", "redis:7.4-alpine")
    versions = (CANDIDATE, args.correction)
    with tempfile.TemporaryDirectory() as directory, args.output.open("x") as out:
        with local_server(directory, image) as (url, connection):
            assert not connection.dbsize()
            for block, pair in enumerate((versions, versions[::-1])):
                for revision in pair:
                    sha = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
                    archive = git("archive", f"{sha}:backend", "app")
                    with tempfile.TemporaryDirectory() as root:
                        with tarfile.open(fileobj=io.BytesIO(archive)) as members:
                            members.extractall(root, filter="data")
                        proc = subprocess.run(
                            [sys.executable, "-IB", Path(__file__).resolve(), "--worker", url],
                            text=True, capture_output=True, cwd=root, check=True,
                            env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ})
                    row = dict(sha=sha, image=image, version=connection.info()["redis_version"], workers=1,
                               slots=2, profile="burst", block=block, **json.loads(proc.stdout))
                    checks = assess(row)["checks"]
                    before, after = row["before"], row["after"]
                    checks.update(no_wakeup=not (before["waiting"] or after["waiting"]),
                                  released_read=not after["blocked"],
                                  single_connection=after["connections"] == before["connections"] + 1)
                    print(json.dumps(dict(checks=checks, **row), separators=(",", ":")), file=out, flush=True)
                    print(sha[:7], sum(checks.values()), len(checks), round(row["costs"]["drain_s"], 3), flush=True)
            if args.verify_backend:
                test = "tests/test_concurrency_audit.py::"
                proc = subprocess.run([
                    sys.executable, "-m", "pytest", "-q", "--tb=short",
                    test + "test_real_redis_atomic_rate_counter_across_clients",
                    test + "test_real_parallel_browser_context_storage_isolation",
                ], cwd=args.verify_backend, text=True, capture_output=True,
                   env={**{k: os.environ[k] for k in ENVIRONMENT if k in os.environ}, "ADBOT_TEST_REDIS_URL": url})
                if proc.returncode or not proc.stdout.splitlines()[-1].startswith("2 passed"):
                    raise RuntimeError("Service or browser confirmation failed")
                print("Separate smoke tests:", proc.stdout.splitlines()[-1])
        print("Server removed.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2])
    else:
        cli = argparse.ArgumentParser()
        cli.add_argument("output", type=Path)
        cli.add_argument("correction")
        cli.add_argument("--verify-backend", type=Path)
        run(cli.parse_args())
