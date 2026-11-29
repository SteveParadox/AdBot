"""Durable document ingestion on native jobs and lease-fenced workers."""
import asyncio
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import replace
from pathlib import Path
from pydantic import Field
from sqlalchemy import delete, func, select
from ..concurrency import database_call
from ..config import settings
from ..db import Job, Session, emit, transaction
from ..jobs import check_capacity, owned_job
from ..research.pdf_parser import ENV_KEYS, parse_pdf
from .contracts import Contract, ExecutionIdentity, ResourceExhausted
from .governance import authorize, consume, event, identity_context, locked_workspace
from .tables import Chunk, Document, Record

TYPES = {'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
         'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
         'csv': 'text/csv', 'html': 'text/html', 'htm': 'text/html', 'md': 'text/markdown',
         'markdown': 'text/markdown', 'json': 'application/json', 'xml': 'application/xml', 'txt': 'text/plain',
         'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'tiff': 'image/tiff'}


def ingest(identity, filename, body):
    if not body or len(body) > settings().ai_document_max_bytes:
        raise ValueError('Empty or oversized document')
    if not re.fullmatch(r'[\w .()-]{1,160}', filename, re.UNICODE) or filename.startswith('.'):
        raise ValueError('Use a plain filename without paths or control characters')
    suffix = filename.rsplit('.', 1)[-1].lower()
    if suffix not in TYPES:
        raise ValueError('Unsupported document type')
    fingerprint = hashlib.sha256(body).hexdigest()
    with transaction() as session:
        check_capacity(session)
        locked_workspace(session, identity.owner)
        _, policy = authorize(identity, session)
        existing = session.scalar(select(Document).where(Document.owner == identity.owner, Document.content_hash == fingerprint))
        if existing:
            return {'id': existing.id, 'job_id': existing.job_id, 'deduplicated': True}
        if session.scalar(select(func.count()).select_from(Document).where(Document.owner == identity.owner)) >= settings().ai_document_max_per_workspace:
            raise ResourceExhausted('Workspace document quota exhausted')
        parent = session.scalar(select(Document).where(Document.owner == identity.owner, Document.filename == filename)
                                .order_by(Document.created_at.desc(), Document.id).limit(1))
        job = Job(owner=identity.owner, website_id=None, job_type='document', payload_hash=fingerprint,
                  snapshot={'allowed_domains': [], 'configuration': {'max_duration_seconds': 40}, 'document_version': 1})
        session.add(job)
        session.flush()
        row = Document(owner=identity.owner, job_id=job.id, filename=filename, media_type=TYPES[suffix],
            content_hash=fingerprint, payload=body, expires_at=time.time()+policy.document_retention_days*86400,
            metadata_json={'parser_version': 1, 'bytes': len(body),
                'document_version': parent.metadata_json.get('document_version', 1)+1 if parent else 1,
                'supersedes': parent.id if parent else None})
        session.add(row)
        session.flush()
        emit(session, job.id, 'document_queued', 'Document ingestion queued')
        event(session, identity, 'document', 'queued', bytes=len(body))
        return {'id': row.id, 'job_id': job.id, 'deduplicated': False}


async def parse_document(body, suffix):
    if not body or len(body) > settings().ai_document_max_bytes:
        raise ValueError('Empty or oversized document')
    if suffix == 'pdf':
        result = await parse_pdf(body)
        if not any(page['text'].strip() or page['tables'] for page in result['pages']):
            raise ValueError('No extractable PDF text; OCR adapter required')
        return {**result, 'location_kind': 'page', 'extractor': 'native-pdf-v1'}
    process = await asyncio.create_subprocess_exec(sys.executable, '-I', str(Path(__file__).with_name('document_worker.py')),
        suffix, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        env={k: v for k, v in os.environ.items() if k.upper() in ENV_KEYS})
    try:
        async with asyncio.timeout(15):
            async def feed():
                try:
                    process.stdin.write(body)
                    await process.stdin.drain()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    process.stdin.close()
            async def read():
                data = bytearray()
                while chunk := await process.stdout.read(65536):
                    data.extend(chunk)
                    if len(data) > 1100000:
                        raise ValueError('Document parser output exceeded limit')
                return json.loads(data)
            async with asyncio.TaskGroup() as group:
                group.create_task(feed())
                output = group.create_task(read())
            if await process.wait() != 0:
                raise ValueError('Document extraction failed, exceeded limits, or requires OCR')
            result = output.result()
            if (not isinstance(result, dict) or len(result.get('pages', [])) > 40
                    or sum(len(p['text']) for p in result['pages']) > 180000):
                raise ValueError('Invalid parser response')
            return result
    except ExceptionGroup:
        raise ValueError('OCR adapter required for images' if suffix in {'png', 'jpg', 'jpeg', 'webp', 'tiff'}
                         else 'Document parser communication failed') from None
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        while await process.stdout.read(65536):
            pass
        await process.wait()


def chunks(pages):
    ordinal = 0
    for page in pages:
        value, offset = page['text'], 0
        while offset < len(value) and ordinal < 240:
            end = min(len(value), offset+1800)
            boundary = value.rfind('\n', offset+600, end)
            if end < len(value) and boundary > offset:
                end = boundary+1
            text = value[offset:end]
            if text.strip():
                ordinal += 1
                yield ordinal, page['page'], text, {'offset': offset, 'end': end}
            offset = end


class DocumentRunner:
    def __init__(self, job_id, token):
        self.id, self.token = job_id, token
        self.gate = asyncio.Event()
        self.gate.set()
        self.cfg = {'max_duration_seconds': 40, 'retries': 1}
        with Session() as session:
            job = owned_job(session, job_id, token)
            row = session.scalar(select(Document).where(Document.job_id == job_id))
            if not row:
                raise ValueError('Document no longer exists')
            self.owner, self.filename, self.body = job.owner, row.filename, row.payload
        self.result, self.embeddings = None, {}

    async def run(self):
        if not settings().ai_infrastructure_enabled:
            raise ValueError('AI infrastructure is disabled')
        await self.gate.wait()
        identity = identity_context.get() or ExecutionIdentity(self.owner, self.id, self.id.replace('-', ''), self.token)
        await database_call(consume, identity, 'document_bytes', len(self.body or b''))
        self.result = await parse_document(self.body, self.filename.rsplit('.', 1)[-1].lower())
        if settings().ai_embedding_provider_index is not None:
            from .knowledge import index_embeddings
            try:
                self.embeddings = await index_embeddings(identity, list(chunks(self.result['pages'])))
            except Exception:
                self.result['embedding_status'] = 'unavailable_lexical_index_preserved'
        await self.gate.wait()
        await database_call(authorize, identity)

    def persist(self, session):
        job = session.get(Job, self.id)
        if not job or job.lease_token != self.token or job.lease_until <= time.time() or job.cancel_requested:
            raise ValueError('Document worker lease no longer valid')
        current = identity_context.get() or ExecutionIdentity(self.owner)
        authorize(replace(current, task_id='', lease_token=''), session)
        row = session.scalar(select(Document).where(Document.job_id == self.id))
        if not row or row.expires_at <= time.time() or self.result is None:
            raise ValueError('Document expired or ingestion incomplete')
        session.execute(delete(Chunk).where(Chunk.document_id == row.id))
        count = 0
        for ordinal, page, value, location in chunks(self.result['pages']):
            metadata = {**location, 'content_hash': row.content_hash, 'trusted': False, 'parser': self.result['extractor']}
            if ordinal in self.embeddings:
                metadata['embedding'] = self.embeddings[ordinal]
            session.add(Chunk(document_id=row.id, owner=self.owner, ordinal=ordinal, page=page, text=value, metadata_json=metadata))
            count += 1
        row.metadata_json = {**row.metadata_json, **{k: v for k, v in self.result.items() if k != 'pages'},
                             'tables': [dict(page=p['page'], rows=p['tables']) for p in self.result['pages'] if p['tables']],
                             'chunks': count}
        row.payload = None
        event(session, current, 'document', 'indexed', chunks=count)


class MetadataUpdate(Contract):
    expected_revision: int = Field(0, ge=0)
    country: str | None = Field(None, pattern=r'^[A-Z]{2}$')
    published_at: float | None = Field(None, ge=0, le=4102444800)


def annotate(identity, identifier, data):
    with transaction() as session:
        locked_workspace(session, identity.owner)
        authorize(identity, session)
        row = session.get(Document, identifier)
        if not row or row.owner != identity.owner or row.expires_at <= time.time():
            raise ValueError('Document not found')
        revision = row.metadata_json.get('metadata_revision', 0)
        if revision != data.expected_revision:
            raise ResourceExhausted('Document metadata revision changed')
        row.metadata_json = {**row.metadata_json, 'country': data.country, 'published_at': data.published_at,
                             'metadata_revision': revision+1, 'metadata_origin': 'workspace_annotation'}
        session.add(Record(owner=identity.owner, kind='document_metadata', name=identifier, version=revision+1,
                           value=data.model_dump(exclude={'expected_revision'})))
        event(session, identity, 'document', 'annotated', revision=revision+1)
        return {'revision': revision+1, 'metadata': row.metadata_json}
