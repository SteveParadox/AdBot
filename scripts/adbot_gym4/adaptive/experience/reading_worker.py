"""One budgeted, read-only Chromium task. Only the request and initial address enter."""

import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


async def execute(checkout, request):
    from lab import application, admit, execute_queued

    site = request["origin"]
    with (
        TemporaryDirectory() as tmp,
        application(
            checkout,
            Path(tmp),
            env={
                "ADBOT_ADAPTIVE_INTELLIGENCE": "true",
                "ADBOT_ADAPTIVE_LEARNING": "true",
                "ADBOT_FIXTURE_PORT": str(urlsplit(site).port),
            },
        ) as client,
    ):
        from app.scheduler import tick

        response, preview = admit(
            client,
            site,
            request["objective"],
            options=dict(
                adaptive=True,
                adaptive_learning=request["sampling"],
                max_steps=request["budget"],
            ),
            config=dict(max_pages=request["budget"], browser="chromium"),
        )
        result = dict(admission=response.status_code, preview=preview.status_code)
        if response.status_code != 201:
            return result
        identifier = response.json()["id"]
        tick()
        result.update(
            await execute_queued(identifier, interrupt_after=request["interrupt"])
        )
        task = client.get("/api/agent/tasks/" + identifier).json()
        output = task.get("result") or {}
        inventory = output.get("directory", {})
        return dict(
            result,
            state=task["status"],
            complete=output.get("verification", {}).get("complete"),
            outcome=task["execution_state"].get("objective_outcome", {}).get("outcome"),
            records=[r["name"] for r in inventory.get("records", [])],
            population=inventory.get("unique_records"),
            reasoning=task.get("reasoning"),
            usage=task.get("learning"),
            requests=task["model_calls"],
            pages=task["pages_visited"],
            tokens=task["prompt_tokens"] + task["completion_tokens"],
        )


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[2])
    print(
        json.dumps(
            asyncio.run(execute(Path(sys.argv[1]), json.load(sys.stdin))),
            allow_nan=False,
        )
    )
