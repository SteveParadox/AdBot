import hashlib

import httpx
import pytest

from app.cognition.memory import embeddings, service
from app.cognition.memory.schemas import Candidate
from app.config import settings
from app.db import MemoryEmbedding, Session, transaction
from conftest import KEY

OWNER = hashlib.sha256(KEY.encode()).hexdigest()


@pytest.fixture
def configured(monkeypatch):
    cfg = settings()
    for name, value in {"memory_enabled": True, "memory_vector_enabled": True,
            "memory_embedding_provider": "local", "memory_embedding_model": "fixture-embed-v1",
            "memory_embedding_dimensions": 3, "ai_provider": "local", "ai_base_url": "http://127.0.0.1:8766/v1"}.items():
        monkeypatch.setattr(cfg, name, value)
    return cfg


async def test_embedding_batch_cache_and_changed_space(configured, monkeypatch):
    calls = []
    async def send(client, request):
        payload = __import__('json').loads(request.content)
        calls.append(payload)
        return httpx.Response(200, json={"data": [{"index": i, "embedding": [1., 0., .5]}
            for i in reversed(range(len(payload['input'])))]}, request=request)
    monkeypatch.setattr(httpx.AsyncClient, "_send_single_request", send)
    with transaction() as session:
        row = service.ingest(session, OWNER, Candidate(category="semantic", kind="user", content="PostgreSQL memory survives application restart.",
            provenance=[{"type": "user", "reference": "explicit input"}]))
        identifier = row.id
    await embeddings.index_batch()
    assert len(calls) == 1
    with Session() as session:
        assert session.get(MemoryEmbedding, (identifier, embeddings.space())).dimensions == 3
    await embeddings.index_batch()
    assert len(calls) == 1  # persisted revision is the embedding cache
    monkeypatch.setattr(configured, "memory_embedding_revision", "2")
    await embeddings.index_batch()
    assert len(calls) == 2


async def test_delete_during_embedding_cannot_resurrect(configured, monkeypatch):
    with transaction() as session:
        row = service.ingest(session, OWNER, Candidate(category="semantic", kind="user", content="Deleted PostgreSQL memory must not be recreated.",
            provenance=[{"type": "user", "reference": "explicit input"}]))
        identifier = row.id
    rows = embeddings.pending()
    with transaction() as session:
        service.forget(session, service.Scope(OWNER), [identifier])
    embeddings.persist(rows, [[1., 0., .1]], embeddings.space())
    with Session() as session:
        assert session.get(MemoryEmbedding, (identifier, embeddings.space())) is None


async def test_embedding_failure_isolated_from_lexical_recall(configured, monkeypatch):
    async def fail(*args):
        raise TimeoutError
    monkeypatch.setattr(embeddings, "embed", fail)
    with transaction() as session:
        service.ingest(session, OWNER, Candidate(category="semantic", kind="user", content="PostgreSQL task memory is durable across restarts.",
            provenance=[{"type": "user", "reference": "explicit input"}]))
    result = await embeddings.recall(OWNER, "workspace", "PostgreSQL task memory", budget=1500)
    assert result['items']


@pytest.mark.parametrize("values", [[True, .1, .2], [float('inf'), 0., 1.], [0., 0., 0.], [.1, .2]])
def test_invalid_vectors(values, configured):
    with pytest.raises(ValueError):
        service.vector_values(values, 3)
