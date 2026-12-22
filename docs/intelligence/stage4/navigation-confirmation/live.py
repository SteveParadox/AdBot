import threading
import time
import json
import os
import httpx
import pytest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from test_agent import execute, claim, settings
from pydantic import SecretStr

goal = "Click the mock ad for Alpine Coffee once and verify that the Alpine Coffee landing page opens."
events = []


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/coffee" and "clicked=yes" in self.headers.get("Cookie", ""):
            events.append("trusted_click")
        events.append(
            self.path
            if self.path in ("/robots.txt", "/news", "/coffee", "/trusted", "/weather")
            else "other"
        )
        body = {
            "/robots.txt": "User-agent: *\nAllow: /",
            "/news": """<title>Local Daily</title><h1>Local Daily</h1><a href="/weather">Weather</a><aside aria-label="Sponsored"><p>Advertisement</p><a href="/coffee" onclick="if(event.isTrusted) document.cookie='clicked=yes; SameSite=Strict'">Alpine Coffee — Mock Ad</a></aside>""",
            "/coffee": "<title>Alpine Coffee</title><h1>Alpine Coffee landing page</h1><p>Welcome to Alpine Coffee.</p>",
        }.get(self.path, "")
        self.send_response(302 if self.path == "/trusted" else 200 if body else 404)
        if self.path == "/trusted":
            self.send_header("Location", "/coffee")
        self.send_header(
            "Content-Type",
            "text/plain" if self.path == "/robots.txt" else "text/html; charset=utf-8",
        )
        self.end_headers()
        self.wfile.write(body.encode())


@pytest.mark.browser
async def test_click(client, target, monkeypatch):
    assert os.environ.get("ADBOT_FREE_TRIAL") == "confirmed"
    from app.agent.capabilities import WireProfile
    import asyncio

    cfg = settings()
    cfg.ai_wire_profiles = {"groq:openai/gpt-oss-20b": WireProfile(response="object")}
    cfg.ai_reasoning_effort = "low"
    cfg.ai_timeout_seconds = 110
    last = [0]
    cfg.ai_provider = "groq"
    cfg.ai_model = cfg.groq_model = "openai/gpt-oss-20b"
    cfg.ai_max_output_tokens = 1800
    cfg.ai_retries = 2
    cfg.groq_api_key = SecretStr(os.environ.pop("ADBOT_TEST_GROQ_API_KEY"))
    assert (
        cfg.groq_base_url == "https://api.groq.com/openai/v1"
        and cfg.ai_fallback_provider == "disabled"
    )
    calls = []
    from app.agent import model

    old = model.model_clients

    def cloud(providers, **kw):
        assert all(p[0] == "https://api.groq.com/openai/v1" for p in providers)
        kw["trust_env"] = True
        return old(providers, **kw)

    monkeypatch.setattr(model, "model_clients", cloud)
    orig = httpx.AsyncClient.send

    async def watch(self, request, *a, **kw):
        if request.url.host == "api.groq.com":
            assert (
                request.url.scheme == "https"
                and request.url.path == "/openai/v1/chat/completions"
            )
            assert (
                len(calls) < 9
                and json.loads(request.content)["model"] == cfg.groq_model
            )
            await asyncio.sleep(max(0, last[0] + 36 - time.monotonic()))
            last[0] = time.monotonic()
        r = await orig(self, request, *a, **kw)
        if request.url.host == "api.groq.com":
            calls.append(
                [
                    r.status_code,
                    json.loads(request.content)["model"],
                    r.headers.get("retry-after"),
                ]
            )
        return r

    monkeypatch.setattr(httpx.AsyncClient, "send", watch)
    srv = ThreadingHTTPServer(("127.0.0.1", 8765), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        body = {
            k: v
            for k, v in target.items()
            if k in {"name", "base_url", "allowed_domains", "configuration"}
        }
        body["base_url"] = "http://127.0.0.1:8765/news"
        body["configuration"]["max_duration_seconds"] = 300
        body["authorized"] = True
        assert (
            client.patch("/api/websites/" + target["id"], json=body).status_code == 200
        )
        start = time.monotonic()
        res = client.post(
            "/api/agent/tasks",
            json=dict(
                website_id=target["id"],
                objective=goal,
                mode="autonomous",
                max_steps=7,
                max_tokens=50000,
                memory_enabled=False,
            ),
        )
        report = dict(goal=goal, admission=res.status_code, events=events, calls=calls)
        if res.status_code == 201:
            id = res.json()["id"]
            await execute(*claim())
            base = "/api/agent/tasks/" + id
            j = client.get(base).json()
            steps = client.get(base + "/steps").json()["items"]
            report.update(
                tokens=[j.get("prompt_tokens"), j.get("completion_tokens")],
                status=j.get("status"),
                error=j.get("error_message"),
                steps=[
                    [
                        (s.get("decision") or {}).get("decision"),
                        s.get("status"),
                        s.get("outcome", {}).get("error"),
                    ]
                    for s in steps
                ],
                verified=((j.get("result") or {}).get("verification") or {}).get(
                    "complete"
                ),
                seconds=round(time.monotonic() - start, 2),
            )
        else:
            report["reason"] = "Admission failed"
        with open(os.environ["OUT"], "x") as f:
            f.write(
                json.dumps(report, indent=2).replace(
                    cfg.groq_api_key.get_secret_value(), "***"
                )
            )
    finally:
        srv.shutdown()
        srv.server_close()
