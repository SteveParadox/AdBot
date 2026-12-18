"""Public benchmark operations. Invoke through replay.py in a disposable working directory."""

import os
import sys

if (
    len(sys.argv) != 3
    or sys.argv[1] not in ("extract", "answer")
    or sys.argv[2] not in ("1", "2", "3", "4", "docs")
):
    raise SystemExit("Run replay.py")
ai = sys.argv[1] == "answer"
if not __debug__ or os.environ.get("BENCHMARK_ACCESS") != (
    "confirmed-free" if ai else "public"
):
    raise SystemExit("Use replay.py and confirm the permitted access")
batch = sys.argv[2]
del sys.argv[1]
from pip._vendor import truststore

truststore.inject_into_ssl()
import asyncio
import datetime as dt
import hashlib
import json
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

wd = Path.cwd()
os.chdir("backend")
sys.path.insert(0, os.getcwd())
src = json.loads((wd / "urls.json").read_text())


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def duration(t):
    return round(time.monotonic() - t, 3)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, data):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if any(
        k and k in text
        for k in [os.getenv("ADBOT_GROQ_API_KEY"), os.getenv("ADBOT_API_KEYS")]
    ):
        raise ValueError("unsafe output suppressed")
    (wd / name).write_text(text)


model = "openai/gpt-oss-20b"
for name in list(os.environ):
    if name.startswith("ADBOT_") and name not in (
        "ADBOT_GROQ_API_KEY",
        "ADBOT_OUTBOUND_PROXY_CONFIG_PATH",
        "ADBOT_OUTBOUND_PROXY_ENABLED",
    ):
        del os.environ[name]
os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_AUTHORIZED_DOMAINS="books.toscrape.com,quotes.toscrape.com,docs.python.org",
    ADBOT_DATABASE_URL="sqlite:///" + secrets.token_hex(6) + ".db",
    ADBOT_AI_PROVIDER="groq" if ai else "disabled",
    ADBOT_AI_MODEL=model,
    ADBOT_AI_RETRIES="0",
    ADBOT_AI_REASONING_EFFORT="low",
    ADBOT_AI_MAX_OUTPUT_TOKENS="1800",
    ADBOT_FIXTURE_MODE="false",
    ADBOT_AGENT_VISUAL_REASONING="false",
)
from app.config import settings
from app.db import Base, engine
from app.jobs import claim
from app.main import app
from app.worker import execute
from fastapi.testclient import TestClient

if ai:
    providers = settings().model_providers()
    assert (
        len(providers) == 1
        and providers[0][0] == "https://api.groq.com/openai/v1"
        and providers[0][2] == model
    )
Base.metadata.create_all(engine)


def post(path, data=None):
    r = client.post(path, json=data)
    if r.status_code >= 400:
        print("request error", r.status_code, flush=True)
    return r.raise_for_status().json()


def get(path):
    return client.get(path).raise_for_status().json()


def register(name, urls, selector=None):
    return post(
        "/api/websites",
        dict(
            name=name,
            base_url=urls[0],
            allowed_domains=[urlsplit(urls[0]).hostname],
            authorized=True,
            configuration=dict(
                max_pages=5,
                max_depth=3,
                delay_seconds=2,
                respect_robots=True,
                retries=0,
                screenshots=True,
                wait_selector=selector,
                max_duration_seconds=240,
                discover_links=False,
                allowed_patterns=urls,
            ),
        ),
    )


async def runjob(jid):
    job = claim()
    assert job and job[0] == jid
    start = time.monotonic()
    await execute(*job)
    return duration(start)


def run():
    global client
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + os.environ["ADBOT_API_KEYS"]
        asyncio.run(main())


import httpx

BASE = "https://api.groq.com/openai/v1"
MAX_OUTPUT = 1800


class Meter:
    """Meter actual HTTPS exchanges, including rejected requests and schema negotiation."""

    def __init__(self, limit, model):
        self.model = model
        self.task_start = 0
        self.limit = limit
        self.calls = []
        self.stop = None
        self.next_request = 0
        self.remaining = 8000
        self.updated = 0

    async def admit(self, request):
        if request.method != "POST" or str(request.url) != BASE + "/chat/completions":
            raise ValueError("Unexpected destination")
        body = json.loads(request.content)
        if (
            body.get("model") != self.model
            or body.get("tools")
            or body.get("n", 1) != 1
        ):
            raise ValueError("Unexpected inference settings")
        maximum = body.get("max_completion_tokens", body.get("max_tokens"))
        if not 0 < maximum <= MAX_OUTPUT or self.stop or len(self.calls) >= self.limit:
            self.stop = self.stop or "budget"
            raise RuntimeError("Benchmark stopped")
        if len(self.calls) - self.task_start >= ceiling:
            from app.agent.model import ModelCallBudgetExceeded

            raise ModelCallBudgetExceeded("Per-case benchmark ceiling")
        now = time.monotonic()
        estimate = min(8000, len(request.content) / 3 + 256 + maximum)
        wait = max(
            0,
            self.next_request - now,
            self.updated + (estimate - self.remaining) / 130 - now,
        )
        await asyncio.sleep(wait)
        self.started = time.monotonic()
        self.next_request = self.started + 6.2
        self.calls.append(
            {
                "wait_s": round(wait, 3),
                "request_bytes": len(request.content),
                "format": body.get("response_format", {}).get("type"),
                "max_output": maximum,
            }
        )

    async def measure(self, response):
        await response.aread()
        self.updated = time.monotonic()
        row = self.calls[-1]
        row.update(
            http=response.status_code, seconds=round(self.updated - self.started, 3)
        )
        self.remaining = int(response.headers.get("x-ratelimit-remaining-tokens", 0))
        if "x-ratelimit-remaining-requests" in response.headers:
            row["remaining_requests"] = int(
                response.headers["x-ratelimit-remaining-requests"]
            )
        if response.status_code in {401, 402, 403, 429}:
            self.stop = f"HTTP {response.status_code}"
        if int(response.headers.get("x-ratelimit-remaining-requests", 100)) <= 2:
            self.stop = "daily reserve"
        if response.status_code == 200:
            data = response.json()
            usage = data.get("usage", {})
            row.update(
                input=usage.get("prompt_tokens"),
                output=usage.get("completion_tokens"),
                finish=data["choices"][0]["finish_reason"],
            )
            if data.get("model") != self.model or not all(
                type(row[key]) is int for key in ("input", "output")
            ):
                self.stop = "unverified deployment or usage"


if ai:
    ceiling = 3 if batch == "1" else 6
    meter = Meter(12, model)
    if batch in {"2", "3"}:
        meter.remaining = 0
        meter.updated = time.monotonic()
    original = httpx.AsyncClient.send

    async def measure(self, request, **kw):
        if request.url.host != "api.groq.com":
            return await original(self, request, **kw)
        await meter.admit(request)
        try:
            r = await original(self, request, **kw)
            await meter.measure(r)
            if batch != "1" and r.status_code == 400:
                try:
                    meter.calls[-1]["error_code"] = r.json()["error"]["code"]
                except Exception:
                    pass
            print("GROQ", now(), meter.calls[-1], flush=True)
            return r
        except Exception as e:
            meter.calls[-1]["failure"] = type(e).__name__
            meter.stop = "transport error"
            raise

    httpx.AsyncClient.send = measure
    cases = [
        (entry["case"], entry["urls"], entry["objective"])
        for entry in json.loads((wd / "requests.json").read_text())
        if entry["batch"] == int(batch)
    ]

    async def main():
        results = []
        for name, urls, objective in cases:
            if meter.stop:
                break
            meter.task_start = len(meter.calls)
            site = register(name, urls)
            task = post(
                "/api/agent/tasks",
                {
                    "website_id": site["id"],
                    "objective": objective,
                    "mode": "autonomous",
                    "max_steps": 6,
                    "max_tokens": 20000,
                    "memory_enabled": False,
                    "allow_downloads": False,
                    "allow_form_input": False,
                    "allow_search_input": False,
                },
            )
            r = dict(
                at=now(), name=name, urls=urls, objective=objective, job_id=task["id"]
            )
            r["worker_s"] = await runjob(task["id"])
            url = "/api/agent/tasks/" + task["id"]
            saved = get(url)
            steps = get(url + "/steps")["items"]
            r.update(
                {
                    k: saved.get(k)
                    for k in [
                        "status",
                        "model_calls",
                        "prompt_tokens",
                        "completion_tokens",
                        "error_message",
                        "result",
                        "execution",
                    ]
                }
            )
            r["steps"] = steps
            r["calls"] = meter.calls[meter.task_start :]
            r["stop"] = meter.stop
            results.append(r)
            write("agent" + sys.argv[1] + ".json", results)
            print(
                "CASE",
                now(),
                name,
                r["worker_s"],
                r["status"],
                len(steps),
                r["model_calls"],
                r["stop"],
                r["error_message"],
                flush=True,
            )

    run()

else:
    import csv
    import io

    def field(selector, attribute=None, typ="string"):
        return dict(
            selector=selector,
            attribute=attribute,
            type=typ,
            method="css",
            required=True,
        )

    spec = {
        "docs": (
            "table tbody tr",
            "identifier",
            dict(
                identifier=field("td:first-child a", "title"),
                display=field("td:first-child"),
                description=field("td:nth-child(2)"),
            ),
        ),
        "books": (
            "article.product_pod",
            "product_url",
            dict(
                title=field("h3 a", "title"),
                product_url=field("h3 a", "href", "url"),
                price=field(".price_color", typ="currency"),
                stock=field(".availability"),
                rating=field(".star-rating", "class"),
            ),
        ),
        "quotes": (
            "div.quote",
            "quote",
            dict(
                quote=field("span.text"),
                author=field("small.author"),
                profile=field('a[href*="/author/"]', "href", "url"),
            ),
        ),
    }

    async def main():
        results = []
        for n in range(1, 4):
            for target in (
                ["docs"]
                if batch == "docs"
                else (["quotes", "books"] if n == 2 else ["books", "quotes"])
            ):
                start = time.monotonic()
                urls = [p["url"] for p in src[target]["pages"]]
                selector, identity, fields = spec[target]
                r = dict(target=target, repetition=n, at=now())
                site = register(target + str(n), urls, selector)
                schema = post(
                    "/api/extraction/schemas",
                    dict(
                        definition=dict(
                            name=target + str(n),
                            record_selector=selector,
                            identity_fields=[identity],
                            fields=fields,
                        )
                    ),
                )
                ds = post(
                    "/api/extraction/datasets",
                    dict(
                        name=target + str(n),
                        website_id=site["id"],
                        schema_id=schema["id"],
                        options=dict(
                            ready_selector=selector, pagination_selector="li.next a"
                        ),
                    ),
                )
                root = "/api/extraction/datasets/" + ds["id"]
                job = post(root + "/run")
                endpoint = "/api/jobs/" + job["id"]
                r["job_id"] = job["id"]
                r["worker_s"] = await runjob(job["id"])
                summary = get(endpoint)
                r.update(
                    {
                        k: summary.get(k)
                        for k in ["status", "pages_visited", "error_message"]
                    }
                )
                r["pages"] = get(endpoint + "/pages")["items"]
                r["runs"] = get(root + "/runs")["items"]
                r["records"] = [x["data"] for x in get(root + "/records")["items"]]
                r["setup_through_read_s"] = duration(start)
                r["exports"] = {}
                results.append(r)
                write("extract" + sys.argv[1] + ".json", results)
                print(
                    now(),
                    n,
                    target,
                    r["worker_s"],
                    r["status"],
                    len(r["records"]),
                    [(p["http_status"], p["error"]) for p in r["pages"]],
                    flush=True,
                )
                if not r["records"]:
                    return
                for kind in ["json", "csv"]:
                    artifact = post(root + "/exports", {"format": kind})
                    sec = await runjob(artifact["job_id"])
                    response = client.get(
                        "/api/extraction/exports/" + artifact["job_id"] + "/download"
                    ).raise_for_status()
                    if kind == "json":
                        rows = [x["data"] for x in response.json()["records"]]
                    else:
                        rows = list(
                            csv.DictReader(
                                io.StringIO(response.content.decode("utf-8-sig"))
                            )
                        )
                    r["exports"][kind] = dict(
                        sha256=sha(response.content),
                        size=len(response.content),
                        worker_s=sec,
                        status=response.status_code,
                        records=rows,
                    )
                write("extract" + sys.argv[1] + ".json", results)

    run()
