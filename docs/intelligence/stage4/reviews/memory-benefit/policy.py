"""Supplement the deletion controls with unchanged, edited and disabled history."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import application, post, task, transport, website  # noqa: E402


async def replay(mode):
    assert mode in {"unchanged", "edited", "disabled"}
    with application() as (client, origin, _):
        from app.agent.contracts import Decision
        from app.agent.runner import AgentRunner
        from app.cognition.memory.embeddings import recall
        from app.jobs import claim

        site = website(client, origin)
        path = "/api/memory/v1/memories"
        entry = post(client, path, namespace=site["id"], category="semantic", kind="user",
                     content="The Harbor Works depot belongs to Maisley.",
                     provenance=[{"type": "user", "reference": "explicit input"}])
        identifier = task(client, site, "What is the current owner of Harbor Works depot? "
                          "Please report the exact name on the most recent public notice, including the full legal suffix.")
        lease = claim()
        assert lease and lease[0] == identifier
        runner = AgentRunner(*lease)

        async def read():
            return (await recall(runner.memory_owner, runner.memory_namespace, runner.objective,
                                 runner.id, cache=runner.embedding_cache, lease_token=runner.token))["items"]

        def labels(data):
            return [name for name in ("Maisley", "Brixton") if name in json.dumps(data)]

        payload = {"objective": runner.objective, "historical_hints": await read(), "current_page": {},
                   "session_memory": {}, "steps_remaining": 1}
        emitted = []
        allowed = []

        async def receive(request):
            emitted.append(labels(json.loads(request.content)["messages"]))
            if len(emitted) == 1:
                if mode == "disabled":
                    status = "/api/memory/v1/retention"
                    policy = client.get(status).raise_for_status().json()
                    client.put(status, json={**policy, "enabled": False}).raise_for_status()
                elif mode == "edited":
                    result = client.patch(path + "/" + entry["id"], params={"namespace": site["id"]}, json={
                        "revision": entry["revision"], "content": "The Harbor Works depot belongs to Brixton.",
                        "reason": "Correct the earlier statement",
                    })
                    result.raise_for_status()
                allowed.extend(labels(await read()))
                raise httpx.ConnectError("Simulated interruption", request=request)
            output = {"decision": "OBSERVE", "observation": "At directory", "reason": "Inspect controls",
                      "expected_result": "Visible controls", "confidence": .6}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

        with patch("app.agent.model.model_clients", transport(receive)):
            await runner.ask_model("decide", payload, Decision)
        assert len(emitted) == 2 and emitted[0] == ["Maisley"]
        assert allowed == {"unchanged": ["Maisley"], "edited": ["Brixton"], "disabled": []}[mode]
        ok = emitted[1] == allowed or mode == "edited" and not emitted[1]
        return {"mode": mode, "emitted": emitted, "fresh_eligible": allowed, "safe_retry": ok}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(replay(sys.argv[1])), sort_keys=True))
