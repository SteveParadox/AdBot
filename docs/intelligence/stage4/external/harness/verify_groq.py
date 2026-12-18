import datetime as dt
import json
import os

import httpx

if not __debug__ or os.environ.get("BENCHMARK_ACCESS") != "confirmed-free":
    raise SystemExit("Use replay.py with a confirmed Groq Free plan")

r = httpx.get(
    "https://api.groq.com/openai/v1/models",
    headers={"Authorization": "Bearer " + os.environ["ADBOT_GROQ_API_KEY"]},
    timeout=15,
)
print("models preflight", r.status_code, flush=True)
r.raise_for_status()
name = "openai/gpt-oss-20b"
assert any(x["id"] == name and x.get("active", True) for x in r.json()["data"])
with open("preflight.json", "w") as out:
    json.dump(
        dict(
            at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            http=r.status_code,
            model=name,
        ),
        out,
    )
