"""Only standard-library helpers before selecting the isolated test settings."""

import asyncio
import hashlib
import json
import logging
import os
import secrets
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

HOME = Path(__file__).resolve().parent


def prepare(name, cases):
    assert name.replace("_", "").isalnum()
    path = HOME / f"{name}.expected.json"
    data = json.dumps(cases, indent=2, ensure_ascii=False) + "\n"
    if not path.exists():
        path.write_text(data)
    if path.read_text() != data:
        raise ValueError("Unexpected input changes. Use a fresh run name.")
    print(name, len(cases), hashlib.sha256(data.encode()).hexdigest(), flush=True)
    return path


@contextmanager
def isolated(backend, *, memory=False):
    backend = Path(backend).resolve()
    assert (backend / "app" / "worker.py").is_file()

    def forbid(event, args):
        if event in (
            "socket.connect",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.gethostbyaddr",
            "socket.getnameinfo",
            "subprocess.Popen",
        ):
            raise PermissionError("Connections, DNS and child processes are disabled for this probe")

    sys.addaudithook(forbid)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(backend))
    with tempfile.TemporaryDirectory(dir=HOME, prefix=".synthetic-") as cwd:
        old = os.getcwd()
        work = Path(cwd) / "app"
        work.mkdir()
        os.chdir(work)
        try:
            key = secrets.token_hex(24)  # random, ephemeral local TestClient owner only
            os.environ.clear()
            os.environ.update(
                HOME=cwd,
                TMPDIR=cwd,
                ADBOT_API_KEYS=key,
                ADBOT_DATABASE_URL="sqlite:///" + str(work / "local.sqlite"),
                ADBOT_ARTIFACT_DIR=str(work / "artifacts"),
                ADBOT_REDIS_URL="",
                ADBOT_AI_PROVIDER="local",
                ADBOT_AI_BASE_URL="http://127.0.0.1:1/v1",
                ADBOT_AI_MODEL="synthetic",
                ADBOT_AI_OLLAMA_NATIVE="false",
                ADBOT_ENVIRONMENT="development",
                ADBOT_AUTHORIZED_DOMAINS="",
                ADBOT_BROWSER_SESSION_PERSISTENCE="false",
                ADBOT_AGENT_VISUAL_REASONING="false",
                ADBOT_MEMORY_ENABLED="true" if memory else "false",
                ADBOT_AGENT_MEMORY_ENABLED="true" if memory else "false",
                ADBOT_RESEARCH_ENABLED="true",
                ADBOT_RESEARCH_BROWSER_ENABLED="false",
                ADBOT_RESEARCH_SEMANTIC_RANKING_ENABLED="false",
                ADBOT_RESEARCH_PARALLELISM="1",
                ADBOT_MAX_IO_THREADS="1",
                ADBOT_AGENT_PARALLEL_REVIEW="false",
                ADBOT_MAX_CONCURRENCY="1",
                ADBOT_FIXTURE_MODE="false",
                ADBOT_RATE_PER_MINUTE="5000",
                ADBOT_OUTBOUND_PROXY_CONFIG_PATH=str(work / "empty.json"),
            )
            from app import worker
            from app.db import Base, engine
            from app.main import app
            from fastapi.testclient import TestClient

            assert engine.dialect.name == "sqlite"
            assert engine.url.database == str(work / "local.sqlite")
            with engine.begin() as db:
                db.exec_driver_sql("BEGIN")
                Base.metadata.create_all(db)
            logging.getLogger("httpx").setLevel(logging.WARNING)
            logging.getLogger().setLevel(logging.WARNING)
            app.state.redis = None
            client = TestClient(
                app, headers={"Authorization": "Bearer " + key}
            )  # ASGI only, no background services
            try:
                yield client, worker
            finally:
                client.close()
                engine.dispose()
        finally:
            os.chdir(old)


def compare(row, exp):
    if "error" in row:
        return "probe_error"
    if row["complete"] != exp["expect"]:
        return "false_complete" if row["complete"] else "missed_positive"
    return "as_expected"


def run(name, backend, cases, exercise, *, memory=False):
    path = prepare(name, cases)
    if backend == "--expect":
        return
    if not path.exists():
        raise ValueError("Declare cases before running.")
    with isolated(backend, memory=memory) as env, (HOME / f"{name}.raw.jsonl").open("x") as dest:

        async def loop():
            for data in cases:
                try:
                    row = await exercise(data, *env)
                except Exception as e:
                    import traceback

                    traceback.print_exc()
                    row = {"error": type(e).__name__}
                record = {
                    "key": data["key"],
                    "expected_complete": data["expect"],
                    "judgment": compare(row, data),
                    **row,
                }
                dest.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                dest.flush()
                print(
                    record["judgment"],
                    data["key"],
                    row.get("outcome"),
                    row.get("missing", ""),
                    row.get("issue", ""),
                    flush=True,
                )

        asyncio.run(loop())
