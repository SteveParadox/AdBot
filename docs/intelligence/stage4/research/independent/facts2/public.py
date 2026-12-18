"""Mock only the external document/search/model boundary. Use production ingestion, ranking,
provenance, verification, checkpointing, lease, publication and read-back paths."""

import hashlib
import sys
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from cases import cases
from local import run


async def exercise(data, client, worker):
    from app.agent.model import ModelClient
    from app.db import AutomationEvent, Job, ResearchTask, Session
    from app.jobs import claim
    from app.research import service
    from app.research.retrieval import Document
    from app.research.search import Hit
    from sqlalchemy import select

    docs = data["docs"]
    urls = [
        "https://evidence" + ("0" if data.get("same_domain") else str(i)) + f".example/read-{i}"
        for i in range(len(docs))
    ]
    calls = []

    class Search:
        names = ["synthetic"]

        def __init__(self, owner, metrics, reserve, **kwargs):
            self.reserve = reserve

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def search(self, query, country, freshness, **kwargs):
            if not await self.reserve():
                return []
            return [
                Hit(
                    f"Bulletin {i}",
                    url,
                    url,
                    docs[i],
                    "synthetic",
                    urlsplit(url).hostname,
                    None,
                    time.time(),
                    i + 1,
                    "web",
                    {},
                    query,
                )
                for i, url in enumerate(urls)
            ]

    class Fetch:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def retrieve(self, hit, *args):
            i = urls.index(hit.url)
            text = docs[i]
            return Document(
                hit.url,
                hit.url,
                hit.title,
                None,
                None,
                time.time(),
                hashlib.sha256(text.encode()).hexdigest(),
                [text],
                [],
                {},
                None,
                None,
                {},
            )

    async def model(self, kind, payload, schema, account, **kwargs):
        match = {docs.index(row["quote"]): row["id"] for row in payload.get("evidence", [])}

        def ids(items):
            return [match[i] if i != 99 else "0000000000000000" for i in items]

        proposals = [p for p in data["proposals"] if all(i in match or i == 99 for i in p["docs"])]
        if kind == "research_synthesis":
            value = dict(
                claims=[dict(text=p["text"], evidence=ids(p["docs"]), kind=p["kind"]) for p in proposals]
            )
        elif kind == "research_verify":
            checks = []
            for n, c in enumerate(payload["candidates"]):
                p = next(
                    p for p in proposals if p["text"] == c["text"] and ids(p["docs"]) == c["evidence"]
                )
                if p["status"] != "omit":
                    checked = ids(p["verifier"]) if p["verifier"] is not None else c["evidence"]
                    checks.append(dict(claim=n, status=p["status"], evidence=checked))
            value = dict(checks=checks)
        elif kind == "research_plan":
            value = dict(queries=[])
        else:
            raise AssertionError(kind)
        calls.append({"kind": kind, "offered": match, "reply": value})
        # Test-only deterministic reservation. This is not a provider cost measurement.
        reserved = await account(128, 64, 0, True, None)
        await account(128, 64, 0, False, reserved)
        return schema.model_validate(value)

    from app.research.runner import ResearchRunner

    original = ResearchRunner.run

    async def boundary(self):
        await original(self)
        if data.get("boundary"):
            from after import interrupt

            interrupt(data["boundary"], self, self.result)

    root = "/api/research/v1"
    with (
        patch.object(service, "ProviderPool", Search),
        patch.object(service, "Fetcher", Fetch),
        patch.object(ModelClient, "request", model),
        patch.object(ResearchRunner, "run", boundary),
    ):
        created = client.post(root + "/query", json=dict(question=data["question"], mode=data["mode"]))
        assert created.status_code == 202, created.text
        key, token = claim()
        assert key == created.json()["id"]
        await worker.execute(key, token)
    out = client.get(root + "/tasks/" + key)
    assert out.status_code == 200
    summary = out.json()
    result = summary["result"]
    verify = result.get("verification", {})
    observed = client.get(root + "/tasks/" + key + "/evidence").json()["items"]
    with Session() as db:
        job = db.get(Job, key)
        task = db.get(ResearchTask, key)
        events = list(
            db.scalars(
                select(AutomationEvent).where(AutomationEvent.job_id == key).order_by(AutomationEvent.id)
            )
        )
        chunks = [ev.details["text"] for ev in events if ev.event_type == "answer_chunk"]
        events = [ev.event_type for ev in events]
        flags = {
            "same_answer": result.get("answer") == task.result.get("answer"),
            "same_verdict": verify == task.result.get("verification", {}),
            "same_claims": result.get("claims") == task.result.get("claims"),
            "same_evidence": observed == task.result.get("evidence", []),
            "checkpoint_cleared": "research_checkpoint" not in job.execution_state,
            "same_stream": chunks == [p for p in result.get("answer", "").split("\n\n") if p],
            "one_completion": events.count("completed") == 1,
        }
        issue = summary["error"] or ""
        from after import stored

        retained = stored(db, key)
    quality = summary.get("quality")
    outcome = verify.get("outcome")
    complete = (
        summary["status"] == "completed"
        and quality == "complete"
        and verify.get("complete") is True
        and outcome == "verified_complete"
    )
    raw = dict(
        status=summary["status"],
        quality=quality,
        outcome=outcome,
        complete=complete,
        issue=issue,
        missing=verify.get("missing", []),
        verification=verify,
        evidence=[
            {
                k: r[k]
                for k in ("id", "quote", "source_id", "source_url", "location", "kind", "content_hash")
            }
            for r in observed
        ],
        claims=result.get("claims", []),
        graph=result.get("evidence_graph", {}),
        notes=result.get("notes", []),
        answer=result.get("answer"),
        model=calls,
        events=events,
        stream=chunks,
        checks=flags,
    )
    if data.get("memory"):
        raw["memory"] = retained
    if data.get("boundary"):
        raw["release_withheld"] = not (result or chunks or retained or "completed" in events)
    elif summary["status"] != "completed" or not all(flags.values()):
        raw["error"] = "execution_or_persistence"
    return raw


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in cases if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
    )
