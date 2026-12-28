"""One site and one isolated task queue. The host switches catalogs between jobs."""

import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit


def emit(data):
    print(json.dumps(data, allow_nan=False, separators=(",", ":")), flush=True)


def receive():
    return json.loads(sys.stdin.buffer.readline(65536))


async def run_task(client, site, info):
    from app.scheduler import tick
    from lab import execute_queued

    start = time.monotonic()
    data = dict(
        website_id=site, objective=info["objective"], mode="autonomous", adaptive=True, adaptive_learning=True,
        adaptive_experience=info["mode"], max_steps=info["limit"], max_tokens=60000, memory_enabled=True,
        visual_reasoning=False, session_persistence=False, allow_form_input=False,
        allow_search_input=False, allow_downloads=False,
    )
    pre = client.post("/api/agent/preview", json=data)
    res = client.post("/api/agent/tasks", json=data)
    out = dict(preview=pre.status_code, admission=res.status_code)
    if res.status_code == 201:
        key = res.json()["id"]
        tick()
        out.update(await execute_queued(key))
        task = client.get("/api/agent/tasks/" + key).json()
        result = task.get("result") or {}
        inventory = result.get("directory", {})
        evidence = {row["id"]: (row["record_subject"], urlsplit(row["url"]).path)
                    for row in result.get("evidence", []) if row.get("verification_status") == "verified"}
        records = []
        for r in inventory.get("records", []):
            refs = r["evidence_ids"]
            records.append([r["name"], [evidence.get(k) for k in refs]])
        out.update(
            records=records, status=task["status"], complete=result.get("verification", {}).get("complete"),
            outcome=task["execution_state"].get("objective_outcome", {}).get("outcome"),
            pages=task["pages_visited"], population=inventory.get("unique_records"), learning=task.get("learning"),
            steps=task["budget"]["effective_max_steps"] - task["budget"]["remaining_steps"],
            requests=task["model_calls"], tokens=task["prompt_tokens"] + task["completion_tokens"],
        )
    out.update(ms=round(1000 * (time.monotonic() - start)))
    return out


async def execute():
    sys.path.insert(0, sys.argv[2])
    from lab import application

    init = receive()
    address = init["address"]
    with TemporaryDirectory() as folder, application(Path(sys.argv[1]), Path(folder), env={
        "ADBOT_ADAPTIVE_INTELLIGENCE": "true",
        "ADBOT_ADAPTIVE_LEARNING": "true",
        "ADBOT_ADAPTIVE_EXPERIENCE": "true",
        "ADBOT_MEMORY_ENABLED": "true",
        "ADBOT_AGENT_MEMORY_ENABLED": "true",
        "ADBOT_FIXTURE_PORT": str(urlsplit(address).port),
    }) as client:
        resp = client.post("/api/websites", json=dict(
            name="Local", base_url=address, allowed_domains=["127.0.0.1"], authorized=True,
            configuration=dict(
                respect_robots=False, delay_seconds=0.1, max_duration_seconds=120, max_pages=16,
                browser=init["browser"], screenshots=False, retries=1, navigation_timeout_ms=5000,
            ),
        ))
        if resp.status_code != 201:
            raise RuntimeError("Local registration failed")
        site = resp.json()["id"]
        if init["prior"]:
            previous = await run_task(client, site, init["prior"])
            rows = client.get("/api/skills/v1").json()["items"]
            proposal = rows[0] if len(rows) == 1 else {}
            prompt = (
                proposal.get("state") == "candidate" and proposal.get("compatible") is True
                and proposal.get("permission") == "prioritize_observed_links"
                and proposal.get("ordering", {}).get("useful") is True
            )
            emit({"task": previous, "review": prompt, "study": proposal.get("ordering")})
            selected = receive()
            begin = time.monotonic()
            code = None
            if prompt and selected:
                response = client.post("/api/skills/v1/" + proposal["id"] + "/review", json={
                    "action": "approve", "digest": proposal["digest"], "revision": proposal["revision"],
                    "acknowledge_ordering": True,
                })
                code = response.status_code
            emit(dict(approval=code, ms=round(1000 * (time.monotonic() - begin))))
        else:
            emit("ready")
        emit(await run_task(client, site, receive()))


if __name__ == "__main__":
    asyncio.run(execute())
