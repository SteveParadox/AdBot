"""Exercise the leased agent using a synthetic observation at the browser boundary.
No actual page, DNS, browser, provider request or credentials are needed.
"""

import hashlib
import re
import socket
import sys
from unittest.mock import patch

from local import run
from sitecases import sitecases


async def exercise(data, client, worker):
    from types import SimpleNamespace

    from app.agent.controller import Controller
    from app.agent.model import ModelClient
    from app.agent.runner import AgentRunner
    from app.config import settings
    from app.db import AgentStep, AgentTask, AutomationEvent, Job, Session
    from app.jobs import claim
    from sqlalchemy import select

    docs = data["docs"]
    calls = []
    extracts = {}
    extract_ids = list(data.get("extract", []))

    class Page:
        def __init__(self, url):
            self.url = url

        def is_closed(self):
            return False

        def on(self, *args):
            pass

    class Context:
        browser = SimpleNamespace(is_connected=lambda: True)

        async def unroute(self, *a, **kw):
            pass

        async def route(self, *a, **kw):
            pass

        def on(self, *a, **kw):
            pass

    async def synthetic(self):
        # Runner.run normally opens the browser and calls execute_page.
        await self.execute_page(Page(self.snapshot["base_url"]), Context())
        if data.get("boundary"):
            from after import interrupt

            interrupt(data["boundary"], self, self.verified_result)

    async def navigate(self, url):
        assert url == self.runner.snapshot["base_url"]
        self.page.url = self.runner.policy.check(url)
        self.tabs["t1"]["history"] = [url]

    async def observe(self, *args, **kwargs):
        title = data["title"]
        headings = data.get("headings", [title] * len(docs))
        chunks = [
            dict(heading=h, quote=q, method="rendered_dom", location=f"block-{i}")
            for i, (q, h) in enumerate(zip(docs, headings, strict=True))
        ]
        if data.get("plain") and not kwargs.get("research"):
            chunks = []
        body = "\n".join([title, *docs])
        return dict(
            url=self.page.url,
            title=title,
            text=body,
            viewport_text=body,
            http_status=data.get("http_status", 200),
            screenshot_path=None,
            elements=[],
            dialogs=[],
            scroll={},
            headings=headings,
            tab_id="t1",
            tabs=[],
            research_chunks=chunks,
            fingerprint=hashlib.sha256(body.encode()).hexdigest(),
            record_groups=[],
        )

    async def act(self, decision, *args, **kwargs):
        if decision.decision == "OBSERVE":
            return {}
        raise AssertionError("Only observation or completion is permitted")

    async def model(self, kind, payload, schema, account, *args, **kwargs):
        rows = payload.get("evidence", payload.get("session_memory", {}).get("evidence", []))
        match = {
            (docs.index(row["quote"]) if row["quote"] in docs else extracts[row["quote"]]): row["id"]
            for row in rows
        }

        def ids(items):
            return [match[i] if i != 99 else "dom-fabricated" for i in items]

        proposals = [p for p in data["proposals"] if all(i in match or i == 99 for i in p["docs"])]
        claims = [dict(text=p["text"], evidence_ids=ids(p["docs"])) for p in proposals]
        if kind == "synthesize" and "excerpts" in payload:
            match = {docs.index(row["quote"]): n for n, row in enumerate(payload["excerpts"], 1)}
            value = dict(numbers=[match[i] for p in data["proposals"] for i in p["docs"] if i in match])
        elif kind == "synthesize":
            value = dict(claims=claims)
        elif kind == "verify":
            checks = []
            for criterion in payload["success_criteria"]:
                met = not data.get("veto")
                citations = list(match.values())
                label = re.match(r"Claim (\d+): (.*)", criterion)
                if label:
                    item = payload["claims"][int(label[1]) - 1]
                    proposed = next((p for p in data["proposals"] if p["text"] == item["text"]), None)
                    citations = item["evidence_ids"]
                    if proposed:
                        if proposed["status"] == "omit":
                            continue
                        if proposed["status"] != "supported":
                            met = False
                        if proposed.get("verifier") is not None:
                            citations = ids(proposed["verifier"])
                checks.append(
                    dict(criterion=criterion, met=bool(met and citations), evidence_ids=citations)
                )
            value = dict(
                checks=checks,
                complete=all(c["met"] for c in checks),
                explanation="Synthetic criterion review.",
            )
        elif kind == "decide":
            value = dict(
                observation="Observed the selected statements.",
                reason="Check the proposed output.",
                confidence=1,
                expected_result="A verified answer.",
            )
            if extract_ids:
                index = extract_ids.pop(0)
                quote = data.get("selected_text", docs[index])
                extracts[quote] = index
                if quote not in str(payload["current_page"]):
                    raise ValueError("Model did not see the requested quotation")
                value.update(decision="EXTRACT", text=quote, source_quote=quote)
            elif claims:
                value.update(decision="COMPLETE", claims=claims)
            else:
                value.update(decision="FAIL", text="Cannot support a conclusion from these observations.")
        elif kind == "route":
            value = (
                dict(informational=True, subject=data["question"])
                if "informational" in schema.model_fields
                else dict(exhaustive_inventory=False, entity_phrase="")
            )
        elif kind == "plan":
            value = payload["seed_plan"]
        else:
            raise AssertionError(kind)
        calls.append(dict(kind=kind, schema=schema.__name__, offered=match, reply=value))
        reserved = await account(
            128, 64, 0, True, {"purpose": kind, "model": "synthetic", "provider": "local"}
        )
        await account(128, 64, 0, False, reserved)
        return schema.model_validate(value)

    root = "/api/agent/tasks"
    with socket.socket() as lease:
        lease.bind(("127.0.0.1", 0))  # OS assigns an unused port. We never listen or connect.
        port = lease.getsockname()[1]
        assert port > 10000
        cfg = settings()
        cfg.fixture_mode = True
        cfg.fixture_port = port
        base = f"http://127.0.0.1:{port}/"
        site = client.post(
            "/api/websites",
            json=dict(
                name="Synthetic source",
                base_url=base,
                authorized=True,
                allowed_domains=["127.0.0.1"],
                configuration=dict(max_duration_seconds=60, delay_seconds=0.1),
            ),
        )
        assert site.status_code == 201, site.text
        created = client.post(
            root,
            json=dict(
                website_id=site.json()["id"],
                objective=data["question"],
                success_criteria=data.get("criteria", []),
                mode="autonomous",
                allow_form_input=False,
                allow_search_input=False,
                allow_downloads=False,
                max_steps=data.get("steps", 1),
                memory_enabled=data.get("memory", False),
            ),
        )
        assert created.status_code == 201, created.text
        key, token = claim()
        assert key == created.json()["id"]
        with (
            patch.object(AgentRunner, "run", synthetic),
            patch.object(Controller, "navigate", navigate),
            patch.object(Controller, "observe", observe),
            patch.object(Controller, "act", act),
            patch.object(ModelClient, "request", model),
        ):
            await worker.execute(key, token)
    out = client.get(root + "/" + key)
    assert out.status_code == 200
    summary = out.json()
    result = summary.get("result") or {}
    verify = result.get("verification", {})
    execution = summary["execution"]
    assessment = execution["assessment"]
    with Session() as db:
        job = db.get(Job, key)
        task = db.get(AgentTask, key)
        events = list(
            db.scalars(
                select(AutomationEvent.event_type)
                .where(AutomationEvent.job_id == key)
                .order_by(AutomationEvent.id)
            )
        )
        steps = list(
            db.scalars(select(AgentStep).where(AgentStep.job_id == key).order_by(AgentStep.number))
        )
        observed = [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "quote",
                    "heading",
                    "source_title",
                    "step_id",
                    "extraction_method",
                    "verification_status",
                )
            }
            for r in task.memory.get("evidence", [])
        ]
        model_steps = [
            {
                "number": s.number,
                "status": s.status,
                "decision": s.decision.get("decision"),
                "capture": [row["quote"] for row in s.observation.get("research_chunks", [])],
            }
            for s in steps
        ]
        failed = task.memory.get("failures", [])
        review = task.memory.get("claim_review", {})
        accepted = execution["verified_evidence_count"]
        flags = {
            "same_claims": result.get("claims") == (task.result or {}).get("claims"),
            "same_verdict": verify == (task.result or {}).get("verification", {}),
            "durable_status": summary["status"] == job.status,
            "verified_event": events.count("goal_verified") == int(summary["status"] == "completed"),
            "consistent_status": execution["coverage_verified"] == (summary["status"] == "completed"),
        }
        issue = job.error_message or ""
        from after import stored

        retained = stored(db, key)
        gaps = task.memory.get("verification_feedback", {}).get("problems", [])
    complete = (
        summary["status"] == "completed"
        and verify.get("complete") is True
        and execution["coverage_verified"]
    )
    outcome = assessment["outcome"]
    raw = dict(
        status=summary["status"],
        partial=result.get("partial", False),
        outcome=outcome,
        complete=complete,
        strategy=execution["strategy"],
        objective_outcome=assessment.get("objective_outcome"),
        issue=issue,
        verified_evidence_count=accepted,
        verification=verify,
        evidence=observed,
        claims=result.get("claims", []),
        missing=gaps,
        model=calls,
        steps=model_steps,
        events=events,
        checks=flags,
        findings=review.get("findings", []),
        failures=[r.get("error") for r in failed],
    )
    if data.get("memory"):
        raw["memory"] = retained
    if not all(flags.values()) or (not model_steps and issue):
        raw["error"] = "execution_or_persistence"
    return raw


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in sitecases if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
    )
