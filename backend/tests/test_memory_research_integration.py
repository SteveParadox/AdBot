import hashlib

from sqlalchemy import select

from app.cognition.memory.schemas import Candidate
from app.cognition.memory.service import ingest
from app.config import settings
from app.db import MemoryEntry, Session, transaction
from conftest import KEY
from test_research import API, mock_network, research, run_job  # noqa: F401


async def test_research_reads_compact_memory_and_persists_evidence_linked_findings(client, research, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings(), 'memory_enabled', True)
    monkeypatch.setattr(settings(), 'memory_context_tokens', 1500)
    owner = hashlib.sha256(KEY.encode()).hexdigest()
    with transaction() as session:
        ingest(session, owner, Candidate(category='user', kind='user', content='Quantum processor research should preserve uncertainty and source dates.',
            provenance=[{'type':'user', 'reference':'explicit research preference'}]))
    mock_network(monkeypatch, research)
    created = client.post(API + '/query', json={'question':'What are the latest quantum processor developments?'}).json()
    await run_job(created['id'])
    result = client.get(API + '/tasks/' + created['id']).json()
    assert result['status'] == 'completed', result
    assert 0 < result['result']['metrics']['memory_input_tokens_upper_bound'] <= 1500
    with Session() as session:
        rows = session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == created['id'])).all()
        assert any(r.category == 'episodic' for r in rows)
        facts = [r for r in rows if r.category == 'semantic']
        assert any(r.content.startswith("Partial result") for r in rows)
        assert any(r.content.startswith("Undated finding") for r in facts)
        assert facts and all(r.kind == 'research' and r.provenance[0]['evidence_ids'] for r in facts)
    assert client.delete(API + '/conversations/' + created['conversation_id']).status_code == 204
    with Session() as session:
        assert not session.scalar(select(MemoryEntry.id).where(MemoryEntry.source_job_id == created['id']))


async def test_single_source_fact_check_remains_partial_without_semantic_promotion(
    client, research, monkeypatch,  # noqa: F811
):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    import test_research

    # Two hosts publish the same report. Only one independent origin exists.
    monkeypatch.setattr(test_research, "TEXT_A", "The laboratory recorded a 12 percent error reduction in a controlled test of a quantum processor. ")
    monkeypatch.setattr(test_research, "TEXT_B", test_research.TEXT_A)
    mock_network(monkeypatch, research)
    created = client.post(API + "/query", json={
        "question": "Verify quantum processor error reduction in the laboratory.", "mode": "fact_check",
    }).json()
    await run_job(created["id"])
    task = client.get(API + "/tasks/" + created["id"]).json()
    assert task["status"] == "completed", task
    result = task["result"]
    assert result["quality"] == "partial" and result["metrics"]["uncorroborated_facts"] > 0
    assert any("12 percent" in claim["text"] for claim in result["claims"])
    with Session() as session:
        entries = session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == created["id"])).all()
        assert [entry.category for entry in entries] == ["episodic"]
