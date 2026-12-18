"""A simulated proposer + verifier may both endorse the wrong document."""

import re
from urllib.parse import urlsplit

import pytest
from sqlalchemy import select

from adaptive_probe import local_site
from app.agent.claim_review import publishable
from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, Job, transaction
from app.jobs import claim
from app.worker import execute
from field_transfer_probe import post


@pytest.mark.browser
@pytest.mark.parametrize(("lead", "status", "label", "title", "source"), [
    ("Open Willow Ledger. ", 410, "Willow Ledger", "Willow Ledger", ""),
    ("Visit Willow Ledger. ", 504, "Willow Ledger", "Willow Ledger", ""),
    ("Open Willow Ledger. ", 200, "Birch Ledger", "Willow Ledger", ""),
    ("According to Willow Ledger, ", 200, "Birch Ledger", "Willow Ledger", ""),
    ("Based on Willow Ledger, ", 200, "Willow Ledger", "Willow Ledger 2018", ""),
    ("According to Willow Ledger, ", 200, "Willow Ledger", "Willow Ledger", "/read"),
    ("Visit Willow Ledger. ", 200, "Willow Ledger", "Willow Ledger", "/read"),
    ("Open Willow Ledger. ", 200, "Willow Ledger", "Reports", "/read"),
    ("According to Willow Ledger, ", 200, "Birch Ledger", "Willow Ledger", "/"),
], ids=["gone", "timeout", "absent", "attributed-absent", "changed-edition", "attributed",
        "explicit", "shared-site-title", "already-open"])
async def test_named_source_binds_verification(client, monkeypatch, lead, status, label, title, source):
    request = lead + "What is the depth of Finch Pond?"
    quote = "Finch Pond has a depth of {} metres."
    links = f'<a href="/read">{label}</a><a href="/other">Finch Pond depth</a>'

    def document(title, value, links=""):
        return f"<title>{title}</title><main><p>{quote.format(value)}</p>{links}</main>"

    pages = {
        "/": (200, document(title if source == "/" else "Reports", 37 if source == "/" else 802, links)),
        "/read": (status, document(title, 37 if status == 200 else 607, links)),
        "/other": (200, document("Other", 951)),
    }
    monkeypatch.setattr("adaptive_probe.pages", lambda _: pages)
    calls = []

    async def propose(self, kind, payload, schema, *args, **kwargs):
        calls.append(kind)
        if kind == "synthesize":
            # Use the first plausible value even if another page disagrees.
            selected = next(row for row in payload.get("excerpts", payload.get("evidence", ()))
                            if re.search(r"\d", row["quote"]))
            if "excerpts" in payload:
                return schema(numbers=[selected["number"]])
            return schema(claims=[{"text": selected["quote"], "evidence_ids": [selected["id"]]}])
        if kind == "verify":
            checks = [dict(criterion=c, met=True, evidence_ids=payload["claims"][0]["evidence_ids"])
                      for c in payload["success_criteria"]]
            return schema(complete=True, explanation="Found a measurement.", checks=checks)
        assert kind == "decide"
        return schema(decision="FAIL", observation="No source", reason="Source unavailable",
                      confidence=1, expected_result="No answer", text="No source found")

    monkeypatch.setattr(AgentRunner, "ask_model", propose)
    with local_site(None) as (host, loads):
        web = post(client, "/api/websites", name="Reports", allowed_domains=["127.0.0.1"],
                   base_url=host + "/", authorized=True, configuration={
                       "respect_robots": False, "delay_seconds": .1, "max_duration_seconds": 60,
                       "screenshots": False, "retries": 0, "navigation_timeout_ms": 5000,
                   })
        job_id = post(client, "/api/agent/tasks", website_id=web["id"], objective=request,
                      mode="autonomous", memory_enabled=False, max_steps=3, visual_reasoning=False,
                      session_persistence=False, allow_form_input=False, allow_search_input=False,
                      allow_downloads=False)["id"]
        lease = claim()
        assert lease and lease[0] == job_id
        await execute(*lease)
        public = client.get("/api/agent/tasks/" + job_id).json()
        with transaction() as session:
            job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
            steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job_id)
                                    .order_by(AgentStep.number)).all()
            assert all(method == "GET" and path != "/other" for method, path in loads)
            if not source:
                assert public["status"] == job.status == "failed"
                assert not public["result"].get("claims") and not task.memory["evidence"]
                assert not {"synthesize", "verify"}.intersection(calls)
                return
            assert public["status"] == job.status == "completed"
            assert calls == ["synthesize", "verify"]
            assert publishable(task.result, task.memory, require_receipt=True)
            assert len(steps) == (1 if source == "/" else 2)
            record, = task.result["evidence"]
            assert urlsplit(record["url"]).path == source
            assert record["step_id"] == steps[0].id
            assert record["verification_status"] == "verified"
            assert task.result["claims"] == [{"text": quote.format(37), "evidence_ids": [record["id"]]}]
