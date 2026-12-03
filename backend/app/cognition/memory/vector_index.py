"""Explicit operator-managed ANN indexes. Default retrieval is exact cosine.

Run during a maintenance window only after measuring corpus size/recall/memory.
Extension installation remains a database administrator decision.
"""
import argparse
import hashlib

from sqlalchemy import text

from ...config import settings
from ...db import engine
from .embeddings import space


def index_sql(model, dimensions, kind, lists=100):
    if kind not in {'hnsw', 'ivfflat'} or not 2 <= dimensions <= 2000 or not 1 <= lists <= 10000:
        raise ValueError('Invalid vector index options')
    if len(model) != 64 or any(c not in '0123456789abcdef' for c in model):
        raise ValueError('Use the configured embedding space fingerprint')
    identifier = 'ix_memory_vector_' + hashlib.sha256(f'{model}:{dimensions}:{kind}'.encode()).hexdigest()[:16]
    options = ' WITH (lists = ' + str(lists) + ')' if kind == 'ivfflat' else ''
    return f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {identifier} ON memory_embeddings USING {kind} ((vector_text::vector({dimensions})) vector_cosine_ops){options} WHERE model = '{model}' AND dimensions = {dimensions}"


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--kind', choices=['hnsw', 'ivfflat'], required=True)
    parser.add_argument('--lists', type=int, default=100)
    args = parser.parse_args()
    if engine.dialect.name != 'postgresql' or not space():
        raise ValueError('Configured PostgreSQL embedding space required')
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as connection:
        if not connection.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')")):
            raise ValueError('pgvector is not installed; keep lexical retrieval active')
        connection.execute(text(index_sql(space(), settings().memory_embedding_dimensions, args.kind, args.lists)))


if __name__ == '__main__':
    main()
