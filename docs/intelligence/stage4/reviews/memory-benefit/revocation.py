"""Exercise durable-memory revocation across two inference recovery paths."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import application, post, task, transport, website  # noqa: E402


async def probe(fault):
    with application() as (client, origin, _):
        from app.agent.contracts import Decision
        from app.agent.model import ModelProvidersUnavailable
        from app.agent.runner import AgentRunner
        from app.cognition.memory.embeddings import recall
        from app.jobs import claim

        site = website(client, origin)
        subject = "Stirling dry dock"
        marker = "Bruinford"
        memory_path = "/api/memory/v1/memories"
        entry = post(client, memory_path, namespace=site["id"], category="semantic", kind="user",
                     content=f"The {subject} reports to the {marker} office.",
                     provenance=[{"type": "user", "reference": "explicit user input"}])
        identifier = task(client, site, f"What is the current owner of {subject}? Cite the exact registered name "
                          "as reported on the signed notice, including its legal suffix.")
        lease = claim()
        assert lease and lease[0] == identifier
        runner = AgentRunner(*lease)

        async def read():
            data = await recall(runner.memory_owner, runner.memory_namespace, runner.objective,
                                runner.id, cache=runner.embedding_cache, lease_token=runner.token)
            return data["items"]

        hints = await read()
        assert marker in json.dumps(hints)
        payload = {"objective": runner.objective, "historical_hints": hints, "current_page": {},
                   "session_memory": {}, "steps_remaining": 1}
        path = memory_path + "/" + entry["id"]
        params = {"namespace": site["id"]}
        events = []

        async def revoke():
            assert client.delete(path, params=params).status_code == 204
            assert client.get(path, params=params).status_code == 404
            assert await read() == []
            events.append({"event": "deleted", "fresh_items": 0})

        async def receive(request):
            body = json.loads(request.content)
            initial = not events
            events.append({"event": "model_http", "marker_present": marker in json.dumps(body["messages"])})
            if fault == "transport_retry" and initial:
                await revoke()
                raise httpx.ConnectError("Synthetic connection failure", request=request)
            output = {"decision": "OBSERVE", "observation": "At index", "reason": "Observe controls",
                      "expected_result": "Visible controls", "confidence": .6}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

        send = runner.model.request
        notice = runner.provider_notice

        async def request(*args, **kwargs):
            if fault == "runner_wait" and not events:
                raise ModelProvidersUnavailable([{"provider": "local", "reason": "busy"}], retry_after=0)
            return await send(*args, **kwargs)

        async def notify(kind, *args, **kwargs):
            result = await notice(kind, *args, **kwargs)
            if kind == "model_waiting":
                events.append({"event": "waiting"})
                await revoke()
            return result

        with (patch("app.agent.model.model_clients", transport(receive)),
              patch.object(runner.model, "request", request), patch.object(runner, "provider_notice", notify)):
            await runner.ask_model("decide", payload, Decision)
        assert events[-2] == {"event": "deleted", "fresh_items": 0}
        assert events[-1]["event"] == "model_http"
        return {"fault": fault, "events": events, "reused_after_delete": events[-1]["marker_present"]}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(probe(sys.argv[1])), sort_keys=True))
