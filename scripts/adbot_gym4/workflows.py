"""Exercise committed application transactions using disposable, scoped fixture state."""

from __future__ import annotations

import json
import secrets
import time
from contextlib import ExitStack
from copy import deepcopy
from unittest.mock import patch

import httpx
from pydantic import BaseModel, SecretStr
from sqlalchemy import select

from app.agent.model import ModelClient
from app.agent.planning import evaluate, initial_plan, specification
from app.cognition.memory.integration import task_outcome
from app.cognition.skills.api import Decision
from app.cognition.skills.projection import project
from app.cognition.skills.registry import discover, review
from app.config import settings
from app.db import AgentTask, DataChange, Dataset, ExtractedRecord, ExtractionSchema, Job, Session, Website, transaction
from app.extraction.engine import process_record
from app.extraction.persistence import save_page
from app.extraction.query import DatasetQuery, select_records
from app.extraction.schemas import DatasetOptions
from app.extraction.service import snapshot


def website(session, domain, owner="gym"):
    site = Website(
        owner=owner, name="Fixture " + domain, base_url=f"https://{domain}/", allowed_domains=[domain], configuration={}
    )
    session.add(site)
    session.flush()
    return site


def capture(p, url="https://fixture.org/stock"):
    rows = p["rows"]
    quote = p.get("quote", "\n".join(" | ".join(row) for row in rows))
    check = dict(met=True, evidence_ids=[p.get("reference", "capture-1")])
    proof = dict(complete=p.get("verified", True), checks=[check])
    if p.get("historical"):
        proof["historical_unverified"] = True
    records = [
        dict(source_url=p.get("record_url", url), step_id=p.get("step", 1), fields={"Name": name, "Price": price})
        for name, price in rows
    ]
    if "classification" in p:
        for row in records:
            row["classification"] = p["classification"]
    return {
        "claims": [],
        "verification": proof,
        "evidence": [dict(id="capture-1", url=url, step_id=1, quote=quote, verification_status="verified")],
        "structured_records": records,
        **({"partial": True} if p.get("partial") else {}),
    }


def skill(p):
    try:
        result = project(capture(p), tuple(p.get("fields", ["Name", "Price"])))
    except ValueError:
        return None
    return [row.values for row in result.rows]


def reuse(p, metrics):
    """Task-outcome ingestion, simulated review and retirement, all rolled back."""
    preserved = []

    def outcome(site, rows, arm):
        start = time.perf_counter_ns()
        objective = "List monthly prices"
        result = capture({"rows": rows}, site.base_url + "stock")
        original = deepcopy(result)
        job = Job(owner="gym", website_id=site.id, job_type="agent", status="completed", snapshot={})
        session.add(job)
        session.flush()
        state = initial_plan(specification(objective, [], {}, site.allowed_domains), 20)
        evaluate(state, {"url": site.base_url}, result["evidence"], verified=True, collection_complete=True)
        records = {str(i): deepcopy(row) for i, row in enumerate(result["structured_records"])}
        memory = dict(structured_capture={"records": records}, planning=state, evidence=deepcopy(result["evidence"]))
        task = AgentTask(
            job_id=job.id,
            objective=objective,
            mode="assisted",
            memory=memory,
            options={"memory_enabled": True},
            result=result,
        )
        session.add(task)
        session.flush()
        task_outcome(session, job, objective, task.result)
        session.flush()
        preserved.append({k: v for k, v in task.result.items() if k != "skill_report"} == original)
        metrics[arm + "_us"] = (time.perf_counter_ns() - start) // 1000
        report = task.result.get("skill_report")
        return [r["values"] for r in report["rows"]] if report else None

    def revision(action=None):
        (item,) = discover(session, "gym", 0, 25, website_id=first.id)["items"]
        if action:
            review(
                session, "gym", item["id"], Decision(action=action, digest=item["digest"], revision=item["revision"])
            )
        return item

    with Session() as session:
        first = website(session, "fixture.org")
        other = website(session, "editions.org") if p.get("different_site") else first
        before = outcome(first, [p["source"]], "before")
        pending = outcome(other, p["rows"], "unreviewed")
        revision("approve")
        active = outcome(other, p["rows"], "approved")
        revision("retire")
        retired = outcome(other, p["rows"], "retired")
        return dict(
            before=before,
            unreviewed=pending,
            approved=active,
            retired=retired,
            uses=revision()["uses"],
            source_preserved=all(preserved),
        )


def dataset(p, metrics):
    """Normalize, fence, persist, replay and query using production jobs and schema bindings."""
    schema = p["schema"]
    owner = secrets.token_hex(12)
    domains = sorted({url.split("/")[2] for pages in p["observations"] for url in pages})
    with transaction() as session:
        site = website(session, domains[0], owner=owner)
        site.allowed_domains = domains
        spec = ExtractionSchema(owner=owner, version=1, name=schema["name"], definition=schema)
        session.add(spec)
        session.flush()
        dataset = Dataset(
            owner=owner,
            website_id=site.id,
            schema_id=spec.id,
            name="Records",
            options=DatasetOptions().model_dump(mode="json"),
        )
        session.add(dataset)
        session.flush()
        site_id, dataset_id = site.id, dataset.id

    for pages in p["observations"]:
        token = secrets.token_hex(12)
        with transaction() as session:
            job = Job(
                owner=owner,
                website_id=site_id,
                job_type="agent",
                status="running",
                lease_token=token,
                lease_until=time.time() + 60,
                snapshot={},
            )
            session.add(job)
            session.flush()
            snapshot(session, job, dataset_id)
            job_id = job.id
        for index, (url, raw) in enumerate(pages.items()):
            records = [process_record(row, schema, url) for row in raw]
            save_page(job_id, token, url, records)
            if p["interrupt"] and index == 0:
                # Deliberately lose the lease after a successful first page. The stale
                # writer must be rejected even though this is an idempotent replay.
                old, token = token, secrets.token_hex(12)
                with transaction() as session:
                    session.get(Job, job_id).lease_token = token
                try:
                    save_page(job_id, old, url, records)
                except InterruptedError:
                    metrics["stale_rejected"] = 1
                else:
                    metrics["stale_rejected"] = 0
                save_page(job_id, token, url, records)
        with transaction() as session:
            session.get(Job, job_id).status = "completed"
    with Session() as session:
        result = select_records(session, dataset_id, schema, DatasetQuery.model_validate(p["query"]))
        changes = None
        if p["changes"]:
            pairs = session.execute(
                select(ExtractedRecord, DataChange)
                .join(DataChange, DataChange.record_id == ExtractedRecord.id)
                .where(ExtractedRecord.dataset_id == dataset_id, DataChange.kind != "new")
            )
            changes = sorted([[r.data["code"], event.kind, event.details.get("fields", [])] for r, event in pairs])
        return {"rows": [r.data for r in result], "changes": changes}


class Reply(BaseModel):
    status: str


async def provider(p, metrics):
    """Synthetic transport only. All actual retry/fallback logic belongs to the candidate."""
    client_cls = httpx.AsyncClient
    cfg = settings()
    synthetic = dict(
        ai_provider="groq",
        groq_base_url="https://primary.invalid/v1",
        groq_api_key=SecretStr(secrets.token_urlsafe(32)),
        ai_model="fixture-primary",
        ai_provider_order="",
        ai_fallback_provider="local",
        ai_retries=0,
        ai_fallback_base_url="http://127.0.0.1:11434/v1",
        ai_fallback_model="fixture-local",
    )
    hosts, answers = [], []

    def respond(request):
        host = {"primary.invalid": "primary", "127.0.0.1": "fallback"}[request.url.host]
        hosts.append(host)
        metrics["simulated_calls"] += 1
        metrics["wire_bytes"] += len(request.content)
        value = p["responses"][len(hosts) - 1]
        if type(value) is int:
            return httpx.Response(value)
        content = json.dumps({"field": "invalid"} if value == "schema" else {"status": value})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    def transport(**options):
        return client_cls(transport=httpx.MockTransport(respond), **options)

    with ExitStack() as stack:
        for key, value in synthetic.items():
            stack.enter_context(patch.object(cfg, key, value))
        stack.enter_context(patch.object(httpx, "AsyncClient", transport))
        client = ModelClient()
        metrics.update(simulated_calls=0, wire_bytes=0)
        try:
            for phase in p["phases"]:
                payload = {"objective": p["objective"], "current_page": {"text": "Fixture text. " * 900}}
                reply = await client.request(phase, payload, Reply, lambda *args: (1, 1), timeout_cap_seconds=8)
                answers.append(reply.status)
        finally:
            for field, count in client.usage_totals.items():
                metrics["simulated_" + field] = count
    return {"hosts": hosts, "answers": answers}
