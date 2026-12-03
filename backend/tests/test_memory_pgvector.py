"""Run on a disposable PostgreSQL database with ADBOT_TEST_PGVECTOR=1."""
import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.config import settings
from app.cognition.memory import service
from app.cognition.memory.schemas import Candidate, Correction, Search
from app.cognition.memory.vector_index import index_sql
from app.db import MemoryEntry, engine, transaction
from conftest import KEY

OWNER = hashlib.sha256(KEY.encode()).hexdigest()
pytestmark = pytest.mark.skipif(engine.dialect.name != 'postgresql' or os.environ.get('ADBOT_TEST_PGVECTOR') != '1', reason='Explicit disposable PostgreSQL/pgvector test required')


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings(), 'memory_enabled', True)
    monkeypatch.setattr(settings(), 'memory_vector_enabled', True)
    monkeypatch.setattr(settings(), 'memory_embedding_dimensions', 3)
    with transaction() as session:
        session.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))


def data(content, **kwargs):
    return Candidate(category='semantic', kind='user', content=content, provenance=[{'type':'user', 'reference':'explicit fixture'}], **kwargs)


def test_pgvector_semantic_space_revision_and_owner_fencing():
    model = 'f' * 64
    with transaction() as session:
        correct = service.ingest(session, OWNER, data('The motorcar is a wheeled passenger vehicle.'))
        unrelated = service.ingest(session, OWNER, data('Daffodils bloom during early spring weather.'))
        service.attach_embedding(session, service.Scope(OWNER), correct.id, 1, model, [1., 0., .01])
        service.attach_embedding(session, service.Scope(OWNER), unrelated.id, 1, model, [0., 1., .01])
        alien = service.ingest(session, 'e' * 64, data('An unauthorized identical dense vector must stay private.'))
        service.attach_embedding(session, service.Scope('e' * 64), alien.id, 1, model, [1., 0., 0.])
        expected = correct.id
    with transaction() as session:
        result = service.retrieve(session, service.Scope(OWNER), Search(query='automobile transportation', limit=1), embedding=[1., 0., 0.], model=model)
        assert result['metrics']['vector_used'] is True
        assert result['items'][0]['id'] == expected
        assert not service.retrieve(session, service.Scope(OWNER), Search(query='automobile transportation'), embedding=[1., 0., 0.], model='a' * 64)['items']
        session.get(MemoryEntry, expected).revision = 2
    with transaction() as session:
        result = service.retrieve(session, service.Scope(OWNER), Search(query='automobile transportation'), embedding=[1., 0., 0.], model=model)
        assert expected not in {r['id'] for r in result['items']}


def test_concurrent_corrections_have_single_winner():
    with transaction() as session:
        row = service.ingest(session, OWNER, data('My project preferred language is Python.', subject='project', predicate='language', object='Python'))
        identifier = row.id
    def write(language):
        try:
            with transaction() as session:
                service.correct(session, service.Scope(OWNER), identifier, Correction(revision=1,
                    content=f'My project preferred language is {language}.', object=language, reason='Explicit correction'))
            return 200
        except Exception as exc:
            return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(write, ['Rust', 'Go']))
    assert sorted(results) == [200, 409]


def test_pg_fts_and_ann_index_builds():
    model = 'c' * 64
    with transaction() as session:
        for i in range(60):
            row = service.ingest(session, OWNER, data(f'Project vehicle transport fact record {i} has measured provenance.'))
            service.attach_embedding(session, service.Scope(OWNER), row.id, 1, model, [1., i / 60, .01])
        assert service.retrieve(session, service.Scope(OWNER), Search(query='vehicle transport'))['items']
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as connection:
        for kind in ['hnsw', 'ivfflat']:
            started = time.perf_counter()
            connection.execute(text(index_sql(model, 3, kind, lists=2)))
            print(f'{kind} fixture index build_ms={(time.perf_counter()-started)*1000:.2f}')
        assert connection.scalar(text("SELECT count(*) FROM pg_indexes WHERE indexname LIKE 'ix_memory_vector_%'")) == 2
