"""Factual hints must keep their subject within the ordinary context allowance."""
from copy import deepcopy
import hashlib
import json

import pytest
from sqlalchemy import event, select

from app.agent.claim_review import completion_digest, publishable
from app.agent.model import ModelClient
from app.agent.outcomes import receipt_for
from app.cognition.memory import integration, service
from app.cognition.memory.schemas import Candidate, Search
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, MemoryLink, transaction
from conftest import KEY
from test_research import API, mock_network, research, run_job  # noqa: F401

OWNER = hashlib.sha256(KEY.encode()).hexdigest()
QUESTION = "What is the output rating of West Dyno?"
FIELD = "Output rating: 50 kW"


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    cfg = settings()
    monkeypatch.setattr(cfg, "memory_enabled", True)
    monkeypatch.setattr(cfg, "agent_memory_enabled", True)
    monkeypatch.setattr(cfg, "memory_context_tokens", 600)


def observation(subject, text):
    return {"quote": text, "heading": subject, "source_title": subject, "url": "https://fixture.invalid/details",
            "id": "row", "extraction_method": "rendered_dom", "verification_status": "verified"}


def record(session, scope, subject="West Dyno", text=FIELD, *, change=None, modern=True, question=QUESTION,
           page=None, status="succeeded", publishable_claim=True):
    """Model a completed task, including the independently computed completion receipts."""
    job = Job(owner=scope.owner, website_id=scope.namespace, job_type="agent", status="completed", snapshot={})
    session.add(job)
    session.flush()
    task = AgentTask(job_id=job.id, objective=question, mode="autonomous", options={"memory_enabled": True})
    session.add(task)
    session.flush()
    source = {**observation(subject, text), **(change or {})}
    chunk = {k: source[k] for k in ("quote", "heading", "record_subject", "row") if k in source}
    captured = {"http_status": 200, "title": source["source_title"], "url": source["url"],
                "research_chunks": [chunk], **(page or {})}
    step = AgentStep(job_id=job.id, number=1, status=status, observation=captured)
    session.add(step)
    session.flush()
    row = {"step_id": step.id, **source}
    task.result = {
        "claims": [{"text": text, "evidence_ids": ["row"]}], "evidence": [row],
        "verification": {"complete": True, "checks": [
            {"criterion": criterion, "met": True, "evidence_ids": ["row"]}
            for criterion in (question, f"Claim 1: {text}")]},
    }
    task.memory = {"planning": {"specification": {"objective": question},
                                "plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}},
                   "evidence": [deepcopy(row)]}
    if modern:
        task.memory = {**task.memory, "completion_digest": completion_digest(task.result)}
        job.execution_state = {"objective_outcome": receipt_for(task, job, task.result, publishable=True)}
        # An optimistic terminal receipt cannot make a metadata field
        # answer an explicit question about a named, rendered subject.
        assert publishable(task.result, task.memory, require_receipt=True) is publishable_claim
        assert integration.terminal_receipt_allows_learning(session, job, task)
    session.flush()
    integration.task_outcome(session, job, task.objective, task.result)
    return session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == job.id,
                                                   MemoryEntry.category == "semantic"))


def test_current_subject_recalled_with_exact_source_and_no_extra_permissions(target):
    scope = service.Scope(OWNER, target["id"])
    with transaction() as session:
        other = record(session, scope, "West Dyno Annex", "Output rating: 49 kW",
                       question=QUESTION.replace("Dyno", "Dyno Annex"))
        row = record(session, scope)
        assert row and other
        assert (row.subject, row.predicate, row.object) == ("west dyno", "output rating", "50 kW")
        assert row.content == FIELD and row.state == other.state == "active"
        for query in (QUESTION, "Output rating for West Dyno", "West Dyno's output rating"):
            packet = service.context(session, scope, query)
            hint, = packet["items"]
            assert hint["subject"] == row.subject and hint["content"] == FIELD
            assert hint["provenance"] == [{"type": "research", "reference": f"task:{row.source_job_id}",
                                          "evidence_ids": ["row"]}]
            assert "revalidate" in hint["warning"] and hint["valid_from"] == row.valid_from
            assert packet["tokens_upper_bound"] == len(json.dumps([hint], ensure_ascii=False).encode()) <= 600
            assert not service.context(session, scope, query, 100)["items"]
        for query in ("Output rating for West Dyno Annex 2", "Output rating for East Dyno",
                      "Output rating for Dyno West", "West Dyno rotor type", "What is the output rating?"):
            assert not any(i["kind"] == "research" for i in service.context(session, scope, query)["items"])


@pytest.mark.parametrize("kwargs", [
    {"change": {"source_title": "Other machine"}}, {"change": {"heading": ""}},
    {"change": {"record_subject": "Other machine"}},
    {"change": {"extraction_method": "metadata"}, "publishable_claim": False},
    {"change": {"extraction_method": "metadata"}, "question": "Output rating for West Dyno"},
    {"change": {"step_id": True}}, {"modern": False}, {"question": "Output rating for Dyno West"},
    {"question": "Output rating for West Dyno XL"}, {"question": "West Dyno rotor type"},
    {"change": {"step_id": 828288}}, {"status": "failed"}, {"page": {"http_status": 206}},
    {"page": {"title": "Other machine"}}, {"page": {"url": "https://fixture.invalid/another"}},
    {"page": {"research_chunks": []}},
    {"page": {"research_chunks": [{"quote": FIELD, "heading": "Another unit"}]}},
    {"page": {"research_chunks": [{"quote": FIELD + "0", "heading": "West Dyno"}]}},
    {"change": {"row": True}},
])
def test_ambiguous_or_unreviewed_fields_do_not_become_contextless_facts(target, kwargs):
    with transaction() as session:
        assert record(session, service.Scope(OWNER, target["id"]), **kwargs) is None


def test_single_owned_card_binding_can_differ_from_page_title(target):
    with transaction() as session:
        row = record(session, service.Scope(OWNER, target["id"]),
                     change={"record_subject": "West Dyno", "source_title": "Machines"})
        assert (row.subject, row.predicate, row.object) == ("west dyno", "output rating", "50 kW")


def test_disagreements_are_retained_separately_and_excluded_from_context(target):
    scope = service.Scope(OWNER, target["id"])
    with transaction() as session:
        first = record(session, scope)
        second = record(session, scope, text="Output rating: 500 kW")
        assert first.state == second.state == "disputed"
        assert session.scalar(select(MemoryLink.relation).where(MemoryLink.target_id == first.id)) == "contradicts"
        assert {r["content"] for r in service.graph(session, scope, "West Dyno")["facts"]} == {
            "Output rating: 50 kW", "Output rating: 500 kW",
        }
        assert not any(i["kind"] == "research" for i in service.context(session, scope, QUESTION)["items"])


def test_historical_unbound_fields_visible_in_audit_but_not_prompt_or_resume():
    with transaction() as session:
        job = Job(owner=OWNER, job_type="research", status="completed", snapshot={})
        session.add(job)
        session.flush()
        candidate = Candidate(category="semantic", kind="research", source_job_id=job.id,
                              content="Undated finding, recheck before use: " + FIELD,
                              provenance=[{"type": "research", "reference": f"task:{job.id}", "evidence_ids": ["a"]}])
        old = service.ingest(session, OWNER, candidate, trusted=True)
        scope = service.Scope(OWNER, "workspace")
        assert service.retrieve(session, scope, Search(query=QUESTION))["items"][0]["id"] == old.id
        assert not service.context(session, scope, QUESTION)["items"]
        saved = [{"id": old.id, "revision": old.revision, "subject": "West Dyno"}]
    assert not integration.filter_current(OWNER, saved)


def test_prior_and_current_erasure_fingerprints_remain_effective(target):
    scope = service.Scope(OWNER, target["id"])
    with transaction() as session:
        row = record(session, scope)
        assert service.forget(session, scope, [row.id]) == 1
        assert not record(session, scope)
        assert not record(session, scope, subject="Test Rig", question="Output rating for Test Rig")


def test_public_research_needs_a_self_contained_claim_and_preserves_undated_provenance():
    """Public source titles are not record owners, even for a partial result."""
    good = "West Dyno has a tested output rating of 50 kW."
    bare = [FIELD, FIELD.replace(": ", ":"), FIELD.replace(": ", " = ")]
    evidence = [{"id": str(i), "source_id": "a", "source_title": "West Dyno", "quote": text}
                for i, text in enumerate([good, *bare])]
    claims = [{"kind": "fact", "text": e["quote"], "evidence": [e["id"]], "freshness": "unknown"}
              for e in evidence]
    with transaction() as session:
        job = Job(owner=OWNER, job_type="research", status="completed", snapshot={})
        session.add(job)
        session.flush()
        integration.task_outcome(session, job, QUESTION, {"evidence": evidence, "claims": claims, "quality": "partial"})
        fact, = session.scalars(select(MemoryEntry).where(MemoryEntry.category == "semantic")).all()
        assert fact.content == "Undated finding, recheck before use: " + good and not fact.subject
        assert fact.provenance == [{"type": "research", "reference": f"task:{job.id}", "evidence_ids": ["0"]}]
        saved = [{"id": fact.id, "revision": fact.revision, "subject": "Other", "content": "Other"}]
    current, = integration.filter_current(OWNER, saved)
    assert current["content"].endswith(good) and "subject" not in current


def test_matching_subject_wins_before_candidate_cutoff(target, monkeypatch):
    """Many longer similarly named entities contain every query term."""
    scope = service.Scope(OWNER, target["id"])
    monkeypatch.setattr(settings(), "memory_candidates", 10)
    with transaction() as session:
        for n in range(13):
            name = f"West Dyno Annex {n}"
            other = record(session, scope, name, f"Output rating: {n} kW", question=f"Output rating for {name}")
            assert other
        # Ensure deterministic tie break against the target.
        @event.listens_for(session, "before_flush")
        def last_id(db, *_):
            for row in db.new:
                if isinstance(row, MemoryEntry) and row.category == "semantic":
                    row.id = "z" * 36

        assert record(session, scope)
        item, = service.context(session, scope, QUESTION)["items"]
        assert item["kind"] == "research" and item["subject"] == "west dyno" and item["content"] == FIELD


async def test_public_research_worker_does_not_assign_page_title_to_unowned_field(client, research, monkeypatch):  # noqa: F811
    """Use the public API, normal extraction, citation verification and worker finalization."""
    import test_research

    bare = "Processor calibration: alternate pulse trains under a low-temperature load."
    standalone = "The Atlas processor records calibration errors with a digital counter."
    monkeypatch.setattr(test_research, "TEXT_A", f"{bare} {standalone} {test_research.TEXT_A}")
    mock_network(monkeypatch, research)
    answer = ModelClient.request

    async def simulated(self, kind, data, schema, *args, **kwargs):
        if kind == "research_synthesis":
            return schema(claims=[{"kind": "fact", "text": item["quote"], "evidence": [item["id"]]}
                                  for item in data["evidence"] if item["quote"] in {bare, standalone}])
        if kind == "research_verify":
            return schema(checks=[{"claim": i, "status": "supported", "evidence": item["evidence"]}
                                  for i, item in enumerate(data["candidates"])])
        return await answer(self, kind, data, schema, *args, **kwargs)

    monkeypatch.setattr(ModelClient, "request", simulated)
    created = client.post(API + "/query", json={"question": "What are the latest processor calibration developments?"}).json()
    await run_job(created["id"])
    outcome = client.get(API + "/tasks/" + created["id"]).json()
    assert outcome["status"] == "completed"
    claims = {c["text"]: c for c in outcome["result"]["claims"]}
    assert set(claims) == {bare, standalone} and all(c["kind"] == "fact" for c in claims.values())
    with transaction() as session:
        fact, = session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == created["id"],
                                                         MemoryEntry.category == "semantic")).all()
        assert not fact.subject and fact.content.endswith(standalone)
        assert fact.provenance[0]["evidence_ids"] == claims[standalone]["evidence"]


def test_structured_public_evidence_is_not_a_bare_label():
    with transaction() as session:
        job = Job(owner=OWNER, job_type="research", status="completed", snapshot={})
        session.add(job)
        session.flush()
        text = "West Dyno has an output rating of 50 kW."
        result = {
            "claims": [{"text": text, "evidence": ["cell"], "kind": "fact"}],
            "evidence": [{"id": "cell", "kind": "structured", "source_id": "table",
                          "quote": '{"cells":["West Dyno","50 kW"],"first_row":["Name","Output rating"]}'}],
        }
        integration.task_outcome(session, job, QUESTION, result)
        assert session.scalar(select(MemoryEntry.content).where(MemoryEntry.category == "semantic")) == text


def test_entity_articles_and_connectors_are_part_of_the_subject(target):
    scope = service.Scope(OWNER, target["id"])
    with transaction() as session:
        assert record(session, scope)
        name = "The West Dyno"
        other = record(session, scope, name, "Output rating: 25 kW", question=f"Output rating for {name}")
        assert other
        item, = service.context(session, scope, f"{name}’s output rating")["items"]
        assert item["subject"] == name.casefold() and item["content"] == other.content
        name = "Faculty of Engineering"
        question = f"What is the workshop venue for {name}?"
        row = record(session, scope, name, "Workshop venue: Summit Hall", question=question)
        assert row and row.subject == name.casefold()
        for query in (question, f"{name}'s workshop venue", f"{name}: Workshop venue"):
            item, = service.context(session, scope, query)["items"]
            assert item["subject"] == row.subject


def test_ambiguous_subject_boundary_with_two_observed_facts_requires_clarification(target):
    scope = service.Scope(OWNER, target["id"])
    with transaction() as session:
        assert record(session, scope, "Wall of Stone", "Height: 20 m", question="Height for Wall of Stone")
        assert record(session, scope, "Stone", "Height of wall: 15 m", question="Stone's height of wall")
        ambiguous = service.context(session, scope, "Height of Wall of Stone")
        assert not any(entry["kind"] == "research" for entry in ambiguous["items"])
        for name in ("Wall of Stone", "Stone"):
            query = "Height for Wall of Stone" if name == "Wall of Stone" else "Stone's height of wall"
            item, = service.context(session, scope, query)["items"]
            assert item["subject"] == name.casefold()
