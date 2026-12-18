"""A simulated proposer + verifier may both endorse the wrong document."""

import json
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
    ("Open Willow Ledger. ", 200, "Willow Ledger", "Willow Ledger", "/edition"),
    ("Open Willow Ledger. ", 200, "Other reference", "Reports", ""),
], ids=["gone", "timeout", "absent", "attributed-absent", "changed-edition", "attributed",
        "explicit", "shared-site-title", "already-open", "index-shares-title", "model-substitution"])
async def test_named_source_binds_verification(client, monkeypatch, request, lead, status, label, title, source):
    await _exercise(client, monkeypatch, request.node.user_properties, lead, status, label, title, source)


@pytest.mark.browser
async def test_final_publication_rechecks_link_and_field_receipts(client, monkeypatch):
    await _exercise(client, monkeypatch, [], "Open Willow Ledger. ", 200, "Willow Ledger", "Willow Ledger",
                    "/edition", check_replay=True)


async def _exercise(client, monkeypatch, measurements, lead, status, label, title, source, *, check_replay=False):
    request = lead + "What is the depth of Finch Pond?"
    quote = "Finch Pond has a depth of {} metres."
    link = source if source == "/edition" else "/read"
    links = f'<a href="{link}">{label}</a><a href="/other">Finch Pond depth</a>'

    def document(title, value, links=""):
        return f"<title>{title}</title><main><p>{quote.format(value)}</p>{links}</main>"

    pages = {
        "/": (200, document(title if source in {"/", "/edition"} else "Reports", 37 if source == "/" else 802, links)),
        link: (status, document(title, 37 if status == 200 else 607, links)),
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
        if label == "Other reference":
            return schema(decision="NAVIGATE", url=host + "/other", observation="Other source",
                          reason="Try the other site", confidence=1, expected_result="A number")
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
            claims = public["result"].get("claims", [])
            paths = [urlsplit(row["url"]).path for row in public["result"].get("evidence", [])]
            measurements.append(("worker", json.dumps({
                "status": job.status, "expected_path": source,
                "answer_matches": [row["text"] for row in claims] == ([quote.format(37)] if source else []),
                "paths": [p if p in pages else "unrecognized" for p in paths],
                "requests": len(loads), "unrelated_get": ("GET", "/other") in loads,
                "non_get": sum(method != "GET" for method, _ in loads), "steps": len(steps), "calls": calls,
            })))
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
            if check_replay:
                _check_publication_replay(session, task, steps[0])


def _check_publication_replay(session, task, step):
    """Re-read the step, including changes that left the task snapshot untouched."""
    from copy import deepcopy
    from types import SimpleNamespace

    from app.agent.source_scope import confirmed
    from app.security import Policy

    runner = SimpleNamespace(policy=Policy(["127.0.0.1"]), verified_result=task.result)
    assert confirmed(session, task, runner)
    original = step.outcome
    changed = deepcopy(original)
    changed["evidence_observation"]["research_chunks"][0]["heading"] = "Another measurement"
    step.outcome = changed
    session.flush()
    assert not confirmed(session, task, runner)
    step.outcome = original
    step.observation = {**step.observation, "elements": []}
    session.flush()
    assert not confirmed(session, task, runner)


@pytest.mark.parametrize(("request_name", "label", "slug", "valid"), [
    ("Flat Rock East", "Flat Rock East", "east", True),
    ("Flat Rock East", "Flat Rock West", "east", False),
    ("Flat Rock East", "Flat Rock East", "rock-west", False),
    ("Flat Rock East", "Flat Rock", "east", False),
    ("Flat Rock East", "Old Flat Rock East", "east", False),
    ("Flat Rock East", "Flat Rock East", "old-flat-rock-east", False),
    ("Flat Rock East", "Flat Rock East", "flat-rock-east-2025", False),
    ("the Jasmine Glen author profile", "View", "author/Jasmine-Glen", True),
    ("the Jasmine Glen author profile", "View", "author/Jean-Glen", False),
])
def test_identity_requires_one_complete_label_without_competing_qualifiers(request_name, label, slug, valid):
    from app.agent.discovery import requested_link
    from app.agent.source_scope import observe
    from app.security import Policy

    address = "https://papers.test/" + slug
    entry = dict(ordinary_link=True, role="link", name=label, href=address, visible=True, actionable=True)
    page = {"url": "https://papers.test/", "elements": [entry]}
    assert bool(requested_link(page, request_name, Policy(["papers.test"]), [])) == valid
    store = {"planning": {"specification": {"objective": f"Open {request_name}. What is the rate?"}}}
    assert observe(store, request_name, {"url": address, "title": label}) == valid


@pytest.mark.parametrize("change", ["gone", "moved", "replaced", "ownership", "unchanged"])
def test_live_read_rechecks_quotes_on_restore_without_forgetting_observed_history(change):
    import json
    from app.agent.research import rendered_context
    from app.agent.source_scope import observe, supported

    name = "Grove Survey"
    spec = {"objective": f"According to {name}, what is the current level of Amber Lake?"}
    chunk = {"heading": "Amber Lake", "quote": "The current level of Amber Lake is 4 m."}
    source = {"url": "https://survey.test/entry", "title": name, "http_status": 200, "research_chunks": [chunk]}
    evidence = [{"quote": chunk["quote"], "url": source["url"], **rendered_context(chunk, name)}]
    store = {"planning": {"specification": spec}, "evidence": evidence}
    assert observe(store, name, source) and supported(spec, store, evidence)
    recovered = json.loads(json.dumps(store))
    now = {
        "gone": {"http_status": 410},
        "moved": {"url": "https://survey.test/elsewhere"},
        "replaced": {"research_chunks": [{**chunk, "quote": "Today's reading is unavailable."}]},
        "ownership": {"research_chunks": [{**chunk, "heading": "River Nook"}]},
        "unchanged": {},
    }[change]
    observe(recovered, name, {**source, **now})
    assert recovered["evidence"] == evidence
    assert supported(spec, recovered, evidence) == (change == "unchanged")


@pytest.mark.parametrize(("lead", "expected"), [
    ("Visit the Orchard Almanac. ", "the Orchard Almanac"),
    ("According to willow papers, ", "willow papers"),
    ("As reported by the Bay Times, ", "the Bay Times"),
    ("Based on Green Hall 2040, ", "Green Hall 2040"),
    ("Using the Beacon Notes, ", "the Beacon Notes"),
    ("In the Pine Survey, ", "the Pine Survey"),
    ("On the Oak Registry page, ", "the Oak Registry page"),
    ("From the reference chart, ", None),
    ("According to the summary table, ", None),
    ("Using metric units, ", None),
    ("Using SI units, ", None),
    ("Using ISO dates, ", None),
    ("On the New England coast, ", None),
    ("In the United Kingdom, ", None),
    ("From January to March, ", None),
    ("On the hilltop observatory page, ", "the hilltop observatory page"),
    ("From 2020 to 2022, ", None),
    ("In Lagos, ", None),
    ("On Friday, ", None),
])
def test_source_requirement_preserves_time_format_and_literal_constraints(lead, expected):
    from app.agent.source_scope import required_source

    assert required_source(lead + "What is the distance to Swan Point?") == expected


def test_criterion_source_does_not_replace_an_existing_requirement():
    from app.agent.source_scope import required_source, supported

    question = "What is the rate for Branch 8?"
    rules = ["Answer according to Birch Notice."]
    assert required_source(question, rules) == "Birch Notice"
    assert required_source("What is the rate according to Birch Notice?") == "Birch Notice"
    assert required_source("Using SI units, what is the rate according to Birch Notice?") == "Birch Notice"
    objective = "Open Cedar Notice. " + question
    with pytest.raises(ValueError, match="Different required sources"):
        required_source(objective, rules)
    assert not supported({"objective": objective, "success_criteria": rules}, {}, [])


@pytest.mark.parametrize("status", [400, 501])
def test_unsupported_reads_can_use_observed_alternatives_only_when_unconstrained(status):
    from app.agent.adaptation import read_issue, record_read

    store = {"planning": {"specification": {"objective": "How deep is Linden Pond?"}}}
    page = {"http_status": status}
    record_read(store, 1, "https://pond.test/source", page)
    assert read_issue(store, page, 2, 2) == "unusable_document"
    record_read(store, 2, "https://pond.test/second", page, required=True)
    assert read_issue(store, page, 3, 2) == "required_source_unavailable"


async def test_manual_selection_cannot_reuse_a_quote_from_an_unrelated_observation():
    from app.agent.contracts import Decision
    from app.agent.source_scope import observe

    runner = AgentRunner.__new__(AgentRunner)
    name = runner.factual_destination = "Silver Bulletin"
    runner.memory = {"planning": {"specification": {"objective": f"Open {name}. What is the result?"}},
                     "evidence": []}
    quote = "The latest estimate is 43 parcels."
    page = {"url": "https://bulletin.test/final", "title": name, "http_status": 200,
            "research_chunks": [{"quote": quote, "heading": "Orders"}]}
    assert observe(runner.memory, name, page)
    proposal = Decision(decision="EXTRACT", text=quote, source_quote=quote,
                        reason="Observe the result", observation="A literal number", confidence=1,
                        expected_result="A citation")
    for wrong in ({"url": "https://bulletin.test/other"}, {"title": "Silver Bulletin draft"},
                  {"research_chunks": [], "text": quote}, {"research_chunks": []}):
        with pytest.raises(ValueError):
            await runner.extract(proposal, {**page, **wrong}, 1)
        assert not runner.memory["evidence"]
    row = await runner.extract(proposal, page, 2)
    assert row["step_id"] == 2 and row["source_title"] == name and row["heading"] == "Orders"
