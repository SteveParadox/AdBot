"""A queued Chromium task with a two-page allowance, no answers or hidden pages."""

import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


async def execute(application_path, sample):
    from lab import application, admit, execute_queued

    with TemporaryDirectory() as directory:
        provider = sample.get("provider")
        site = sample["origin"]
        env = dict(
            ADBOT_ADAPTIVE_INTELLIGENCE="true",
            ADBOT_FIXTURE_PORT=str(urlsplit(site).port),
            ADBOT_AI_MAX_OUTPUT_TOKENS="256",
            ADBOT_AI_TIMEOUT_SECONDS="100",
            ADBOT_AI_RETRIES="0",
        )
        if provider:
            env.update(ADBOT_AI_API_KEY=sample.pop("ephemeral"))
        with application(
            application_path, Path(directory), provider=provider, env=env
        ) as client:
            from app.scheduler import tick

            response, preview = admit(
                client,
                site,
                sample["objective"],
                options=dict(
                    adaptive=True,
                    adaptive_advice=bool(provider),
                    max_steps=2,
                    max_tokens=8192,
                ),
                config=dict(
                    max_pages=2, max_duration_seconds=180, retries=0, browser="chromium"
                ),
            )
            output = dict(admitted=response.status_code, preview=preview.status_code)
            if response.status_code != 201:
                return output
            identifier = response.json()["id"]
            tick()
            output.update(await execute_queued(identifier))
            task = client.get("/api/agent/tasks/" + identifier).json()
            result = task.get("result") or {}
            records = (result.get("directory") or {}).get("records", [])
            return dict(
                output,
                state=task["status"],
                verified=result.get("verification", {}).get("complete"),
                outcome=task["execution_state"]
                .get("objective_outcome", {})
                .get("outcome"),
                returned=[r["name"] for r in records],
                resources=task.get("reasoning"),
                calls=task["model_calls"],
                model_ms=task["model_latency_ms"],
                prompt=task["prompt_tokens"],
                output=task["completion_tokens"],
            )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[2])))
    print(
        json.dumps(
            asyncio.run(execute(Path(sys.argv[1]), json.load(sys.stdin))),
            allow_nan=False,
        )
    )
