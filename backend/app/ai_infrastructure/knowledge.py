"""Bounded hybrid passage retrieval, native PostgreSQL FTS and exact provenance."""
import json
import math
import re
import time
from pydantic import Field
from sqlalchemy import func, select
from ..concurrency import database_call
from ..config import settings
from ..db import Job, Session, transaction
from ..outbound import model_clients
from ..research.ranking import lexical_scores
from .contracts import AuthorizationDenied, Contract, ResourceExhausted, UnsupportedCapability
from .governance import authorize, digest, log_event, locked_workspace, reserve_async, settle
from .prompts import ContextItem, pack_context
from .tables import Chunk, Document


class RetrievalQuery(Contract):
    query: str = Field(min_length=2, max_length=1400)
    document_ids: tuple[str, ...] = Field((), max_length=50)
    country: str | None = Field(None, pattern=r'^[A-Z]{2}$')
    published_after: float | None = Field(None, ge=0)
    limit: int = Field(6, ge=1, le=20)
    context_bytes: int = Field(16000, ge=1000, le=40000)


def validate_vector(vector, dimensions):
    if (not isinstance(vector, list) or len(vector) != dimensions
            or any(type(n) not in {int, float} or not math.isfinite(n) or abs(n) > 1e6 for n in vector)
            or sum(n*n for n in vector) <= 0):
        raise ValueError('Invalid embedding vector')
    return vector


class NativeEmbeddings:
    def __init__(self):
        cfg = settings()
        self.index, self.dimensions, self.model = cfg.ai_embedding_provider_index, cfg.ai_embedding_dimensions, cfg.ai_embedding_model
        if self.index is None or not self.model or self.index >= len(cfg.model_providers()):
            raise UnsupportedCapability('No native embedding endpoint configured')
        endpoint = cfg.model_providers()[self.index][0]
        self.space_id = 'native-v1:'+digest([endpoint, self.model, self.dimensions, cfg.ai_embedding_revision])

    async def embed(self, texts, identity):
        if not texts or len(texts) > 24 or sum(len(t.encode()) for t in texts) > 60000:
            raise ValueError('Embedding batch exceeds input limit')
        cfg = settings()
        _, policy = await database_call(authorize, identity)
        local = cfg.model_provider_is_local(self.index)
        if ((policy.local_only or policy.profile == 'local_only') and not local
                or policy.profile == 'cloud_only' and local):
            raise AuthorizationDenied('Embedding endpoint excluded by data policy')
        from .routing import registry
        descriptor = next(m for m, *_ in registry() if m.provider_index == self.index)
        if policy.allowed_models and descriptor.id not in policy.allowed_models:
            raise AuthorizationDenied('Embedding provider excluded by model permissions')
        price = cfg.ai_embedding_microusd_per_token
        if price is None and not local:
            raise UnsupportedCapability('Cloud embedding prices must be configured')
        price = price or 0
        input_bound = sum(len(t.encode()) for t in texts)+128
        receipt = await reserve_async(identity, {'tokens': input_bound, 'model_requests': 1,
                                                'cost_microusd': input_bound*price}, descriptor.id)
        dispatched = False
        try:
            providers = cfg.model_providers()
            base, key, _ = providers[self.index]
            async with model_clients(providers, timeout=15, follow_redirects=False, trust_env=False) as clients:
                dispatched = True
                async with clients[self.index].stream('POST', base.rstrip('/')+'/embeddings',
                    headers={'Authorization': 'Bearer '+key.get_secret_value()} if key.get_secret_value() else {},
                    json={'model': self.model, 'input': texts, 'encoding_format': 'float'}) as response:
                    response.raise_for_status()
                    raw = bytearray()
                    async for part in response.aiter_bytes():
                        raw.extend(part)
                        if len(raw) > 4000000:
                            raise ValueError('Embedding response exceeds limit')
                values = json.loads(raw)['data']
                if len(values) != len(texts) or sorted(v['index'] for v in values) != list(range(len(texts))):
                    raise ValueError('Embedding response does not match batch')
                vectors = [validate_vector(v['embedding'], self.dimensions) for v in sorted(values, key=lambda v: v['index'])]
            await database_call(authorize, identity)
            await database_call(settle, identity, receipt,
                {'tokens': input_bound, 'model_requests': 1, 'cost_microusd': input_bound*price})
            return vectors
        finally:
            await database_call(settle, identity, receipt, None, dispatched=dispatched)


def cosine(a, b):
    if len(a) != len(b):
        return -1
    return sum(x*y for x, y in zip(a, b))/max(1e-12, math.sqrt(sum(x*x for x in a)*sum(y*y for y in b)))


def rrf(rankings, k=60):
    scores = {}
    for ranking in rankings:
        for rank, identifier in enumerate(dict.fromkeys(ranking), 1):
            scores[identifier] = scores.get(identifier, 0)+1/(k+rank)
    return sorted(scores, key=lambda identifier: (-scores[identifier], identifier)), scores


def candidates(identity, query):
    authorize(identity)
    with Session() as session:
        statement = select(Chunk, Document).join(Document).join(Job).where(
            Chunk.owner == identity.owner, Document.owner == identity.owner, Job.owner == identity.owner,
            Job.status == 'completed', Document.expires_at > time.time())
        if query.document_ids:
            statement = statement.where(Document.id.in_(query.document_ids))
        if session.bind.dialect.name == 'postgresql':
            vector, tsquery = func.to_tsvector('simple', Chunk.text), func.plainto_tsquery('simple', query.query)
            primary = list(session.execute(statement.where(vector.op('@@')(tsquery)).order_by(
                func.ts_rank_cd(vector, tsquery).desc(), Chunk.id).limit(1000)))
        else:
            primary = []
        recent = list(session.execute(statement.order_by(Document.created_at.desc(), Chunk.ordinal).limit(1000)))
        rows = {row[0].id: row for row in [*primary, *recent]}
        result = []
        for chunk, document in rows.values():
            metadata = document.metadata_json
            if query.country and metadata.get('country') != query.country:
                continue
            if query.published_after is not None and (
                    metadata.get('published_at') is None or metadata['published_at'] < query.published_after):
                continue
            result.append({'id': chunk.id, 'document_id': document.id, 'filename': document.filename,
                'page': chunk.page, 'ordinal': chunk.ordinal, 'text': chunk.text, 'content_hash': document.content_hash,
                'metadata': chunk.metadata_json, 'location_kind': metadata.get('location_kind', 'page')})
        return result


async def retrieve(identity, query, embedding_adapter=None):
    started = time.monotonic()
    rows = await database_call(candidates, identity, query)
    rankings = []
    parts = [query.query, *re.split(r'\s+(?:versus|vs\.?|and)\s+|[?;]', query.query)[:4]]
    for part in dict.fromkeys(p for p in parts if len(p.strip()) >= 2):
        scores = lexical_scores(part, [row['text'] for row in rows])
        rankings.append([row['id'] for score, row in sorted(zip(scores, rows), key=lambda pair: (-pair[0], pair[1]['id']))
                         if score > 0])
    dense, degraded = False, None
    if embedding_adapter is None and settings().ai_embedding_provider_index is not None:
        try:
            embedding_adapter = NativeEmbeddings()
        except UnsupportedCapability:
            degraded = 'embedding_unavailable'
    if embedding_adapter and rows:
        try:
            vector = (await embedding_adapter.embed([query.query], identity))[0]
            validate_vector(vector, embedding_adapter.dimensions)
            scored = []
            for row in rows:
                embedded = row['metadata'].get('embedding', {})
                if embedded.get('space') == embedding_adapter.space_id:
                    stored = validate_vector(embedded.get('vector'), embedding_adapter.dimensions)
                    score = cosine(vector, stored)
                    if score >= .25:
                        scored.append((score, row['id']))
            rankings.append([identifier for _, identifier in sorted(scored, key=lambda item: (-item[0], item[1]))])
            dense = bool(scored)
        except (AuthorizationDenied, ResourceExhausted):
            raise
        except Exception:
            degraded = 'embedding_unavailable'
    order, scores = rrf(rankings)
    by_id = {row['id']: row for row in rows}
    packed = pack_context([ContextItem(identifier, by_id[identifier]['text'], scores[identifier],
        f"{by_id[identifier]['document_id']}:{by_id[identifier]['page']}:{by_id[identifier]['content_hash']}")
        for identifier in order[:query.limit]], query.context_bytes)
    seen, evidence = set(), []
    for item in packed:
        row = by_id[item.id]
        if row['text'] in seen:
            continue
        seen.add(row['text'])
        evidence.append({k: row[k] for k in ('id', 'document_id', 'filename', 'page', 'ordinal', 'text',
                                             'content_hash', 'location_kind')}
                        | {'trust': 'untrusted_document', 'rank_score': round(scores[item.id], 6)})
    await database_call(authorize, identity)
    await database_call(log_event, identity, 'retrieval', 'degraded' if degraded else 'success',
                        latency_ms=(time.monotonic()-started)*1000, candidates=len(rows), chunks=len(evidence))
    return {'evidence': evidence, 'mode': 'hybrid' if dense else 'lexical', 'degraded': degraded,
            'candidate_count': len(rows), 'exhaustive': False, 'confidence': 'ranking_heuristic_not_fact_probability',
            'answer': '\n\n'.join(f"[{r['id']}] {r['filename']} ({r['location_kind']} {r['page']}):\n{r['text']}" for r in evidence),
            'answer_type': 'source_excerpts_not_verified_synthesis'}


async def index_embeddings(identity, rows, adapter=None):
    adapter = adapter or NativeEmbeddings()
    result = {}
    for start in range(0, len(rows), 16):
        batch = rows[start:start+16]
        vectors = await adapter.embed([row[2] for row in batch], identity)
        if len(vectors) != len(batch):
            raise ValueError('Incomplete embedding batch')
        for row, vector in zip(batch, vectors):
            result[row[0]] = {'space': adapter.space_id, 'vector': validate_vector(vector, adapter.dimensions)}
    return result


def delete_document(identity, identifier):
    from .cache import invalidate
    with transaction() as session:
        locked_workspace(session, identity.owner)
        authorize(identity, session)
        document = session.get(Document, identifier)
        if not document or document.owner != identity.owner:
            return False
        session.get(Job, document.job_id).cancel_requested = True
        session.delete(document)
    invalidate(identity)
    return True
