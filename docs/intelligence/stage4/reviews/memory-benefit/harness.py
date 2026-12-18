"""Isolated local application configuration. Run each experiment in a fresh interpreter."""
import contextlib
import logging
import os
import secrets
import socket
import sys
import tempfile
from pathlib import Path

import httpx


@contextlib.contextmanager
def application():
    for name in tuple(os.environ):
        if name.startswith("ADBOT_"):
            del os.environ[name]
    logging.disable(logging.WARNING)
    with tempfile.TemporaryDirectory() as root, socket.socket() as host:
        host.bind(("127.0.0.1", 0))
        port = host.getsockname()[1]
        keys = [secrets.token_hex(32) for _ in range(2)]
        os.environ.update(
            ADBOT_ENVIRONMENT="development", ADBOT_DATABASE_URL=f"sqlite:///{root}/state.db",
            ADBOT_REDIS_URL="", ADBOT_API_KEYS=",".join(keys), ADBOT_ARTIFACT_DIR=root,
            ADBOT_MEMORY_ENABLED="true", ADBOT_AGENT_MEMORY_ENABLED="true",
            ADBOT_MEMORY_VECTOR_ENABLED="false", ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled",
            ADBOT_MEMORY_CONTEXT_TOKENS="600", ADBOT_AI_PROVIDER="disabled",
            ADBOT_AI_PROVIDER_ORDER=" ", ADBOT_AI_FALLBACK_PROVIDER="disabled",
            ADBOT_BROWSER_SESSION_PERSISTENCE="false", ADBOT_RESEARCH_ENABLED="false",
            ADBOT_FIXTURE_MODE="true", ADBOT_FIXTURE_PORT=str(port), ADBOT_AUTHORIZED_DOMAINS="127.0.0.1",
            ADBOT_RATE_PER_MINUTE="10000", ADBOT_AI_OLLAMA_NATIVE="false", ADBOT_AI_RETRIES="1",
        )
        sys.path.insert(0, str(Path.cwd() / "backend"))
        from fastapi.testclient import TestClient

        from app.config import settings
        from app.db import Base, engine
        from app.main import app

        Base.metadata.create_all(engine)
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + keys[0]})
            settings().ai_provider = "local"
            yield client, f"http://127.0.0.1:{port}", {"Authorization": "Bearer " + keys[1]}
        engine.dispose()


def post(client, path, *, headers=None, **body):
    result = client.post(path, json=body, headers=headers)
    if not result.is_success:
        raise RuntimeError(f"{path} returned HTTP {result.status_code}")
    return result.json()


def website(client, origin, headers=None, path="/desk"):
    return post(client, "/api/websites", name="Cabinet", allowed_domains=["127.0.0.1"],
                base_url=origin + path, authorized=True, headers=headers,
                configuration={"respect_robots": False, "delay_seconds": .1,
                               "max_duration_seconds": 60, "screenshots": False})


def task(client, site, objective, *, remember=True, steps=2, headers=None):
    return post(client, "/api/agent/tasks", website_id=site["id"], headers=headers,
                objective=objective, max_steps=steps, max_tokens=45000, mode="autonomous",
                memory_enabled=remember, allow_form_input=False, allow_search_input=False,
                allow_downloads=False)["id"]


def transport(handler):
    @contextlib.asynccontextmanager
    async def clients(providers, **options):
        assert len(providers) == 1 and options["provider_locality"] == [True]
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as mock:
            yield [mock]

    return clients
