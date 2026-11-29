"""Owner-scoped AI administration and ingestion in the native FastAPI app."""
import hmac
import time
from dataclasses import asdict
from typing import Annotated
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import Field
from sqlalchemy import func, select
from ..api_support import Limit, Offset, Owner, collection
from ..concurrency import database_call
from ..config import settings
from ..db import Job, Session
from .cache import invalidate
from .contracts import AuthorizationDenied, Contract, ExecutionIdentity, PolicyUpdate, ResourceExhausted, UnsupportedCapability
from .documents import MetadataUpdate, annotate, ingest
from .governance import authorize, identity_context, read_policy, write_policy
from .knowledge import RetrievalQuery, delete_document, retrieve
from .policy import simulate
from .prompts import PromptInput, SelectionInput, save_prompt, select_prompt
from .routing import health, rank, registry
from .tables import Budget, Document, Event, Record, Reservation
from .tools import MCPClient, invoke, tool_registry

router = APIRouter(prefix='/api/ai/v1', tags=['AI infrastructure'])


def identity(owner):
    current = identity_context.get()
    return current if current and current.owner == owner else ExecutionIdentity(owner)


def enabled():
    if not settings().ai_infrastructure_enabled:
        raise HTTPException(503, 'AI infrastructure is disabled by the operator')


def guarded(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except AuthorizationDenied as exc:
        raise HTTPException(403, str(exc)) from None
    except ResourceExhausted as exc:
        raise HTTPException(409, str(exc)) from None
    except (UnsupportedCapability, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None


def can_administer(current, token):
    if not current.api_key:
        from .identity import check_current
        return guarded(check_current, current)['role'] == 'admin'
    return any(key.strip() and hmac.compare_digest(token, key.strip())
               for key in settings().ai_infrastructure_admin_keys.get_secret_value().split(','))


async def administrator(owner: Owner, authorization: Annotated[str | None, Header()] = None):
    if not can_administer(identity(owner), (authorization or '').removeprefix('Bearer ')):
        raise HTTPException(403, 'Infrastructure operator permission required')
    return owner


Admin = Annotated[str, Depends(administrator)]


@router.get('/status')
def status(owner: Owner, request: Request):
    return {'version': 1, 'enabled': settings().ai_infrastructure_enabled,
        'can_administer': can_administer(identity(owner), request.headers.get('authorization', '').removeprefix('Bearer ')),
        'adapters': {'native_json': {'version': 1, 'capabilities': ['text', 'json', 'configured_vision']},
                     'streaming': 'unsupported', 'native_anthropic': 'unsupported_use_compatible_gateway'},
        'optional': {'embeddings_configured': settings().ai_embedding_provider_index is not None,
                     'redis_configured': bool(settings().redis_url), 'ocr': 'unavailable',
                     'pgvector_ann': 'unavailable', 'semantic_answer_cache': 'disabled'},
        'limitations': ['retrieval_returns_excerpts', 'quality_scores_are_operator_hints',
                        'mcp_read_only_approved_tools_only', 'sampled_health_not_quality_evaluation']}


@router.get('/policy')
def policy(owner: Owner):
    return guarded(read_policy, identity(owner))


@router.put('/policy')
def update_policy(data: PolicyUpdate, owner: Admin):
    enabled()
    return guarded(write_policy, identity(owner), data)


@router.get('/models')
def models(owner: Owner):
    current = identity(owner)
    guarded(authorize, current)
    items = [m.model_dump(mode='json') | {'provider': provider, 'native_model': model, 'local': local,
             'health': health(current, m.id), 'capability_source': 'operator_or_native_adapter'}
             for m, provider, model, local in guarded(registry)]
    return {'items': items, 'total': len(items)}


@router.get('/profiles')
def profiles(owner: Owner):
    guarded(authorize, identity(owner))
    from .profiles import PRESETS
    return {'version': 1, 'items': [{'id': key, 'ceilings': value, 'grants_permissions': False}
                                   for key, value in PRESETS.items()]}


class RouteQuery(Contract):
    kind: str = Field('classify', pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    input_tokens: int = Field(1000, ge=1, le=1000000)
    output_tokens: int = Field(500, ge=1, le=8000)
    vision: bool = False


@router.post('/routing/diagnose')
def routing(data: RouteQuery, owner: Owner):
    enabled()
    return guarded(rank, identity(owner), data.kind, data.input_tokens, data.output_tokens, vision=data.vision)


class ModelDiscoveryQuery(Contract):
    model_id: str = Field(pattern=r'^[a-zA-Z0-9_.:/-]{1,120}$')


@router.post('/models/discover')
async def model_discovery(data: ModelDiscoveryQuery, owner: Admin):
    enabled()
    from .discovery import discover_models
    try:
        return await discover_models(identity(owner), data.model_id)
    except (ValueError, UnsupportedCapability, AuthorizationDenied):
        raise HTTPException(422, 'Model discovery is unsupported, invalid or unauthorized') from None
    except (httpx.HTTPError, TimeoutError):
        raise HTTPException(502, 'Model discovery endpoint unavailable') from None


@router.post('/cache/invalidate')
def invalidate_cache(owner: Admin):
    enabled()
    return guarded(invalidate, identity(owner))


@router.get('/records/{kind}')
def records(kind: str, owner: Owner, offset: Offset = 0, limit: Limit = 25):
    if kind not in {'prompt', 'prompt_selection', 'policy', 'experiment', 'model_discovery', 'document_metadata'}:
        raise HTTPException(404, 'Unknown registry')
    guarded(authorize, identity(owner))
    with Session() as session:
        return collection(session, select(Record).where(Record.owner == owner, Record.kind == kind)
                          .order_by(Record.created_at.desc(), Record.id), offset, limit)


@router.post('/prompts', status_code=201)
def publish_prompt(data: PromptInput, owner: Admin):
    enabled()
    return guarded(save_prompt, identity(owner), data)


@router.post('/prompts/select')
def activate_prompt(data: SelectionInput, owner: Admin):
    enabled()
    return guarded(select_prompt, identity(owner), data)


@router.post('/documents', status_code=202)
async def upload(request: Request, owner: Owner, filename: Annotated[str, Query(min_length=1, max_length=160)]):
    enabled()
    if request.headers.get('content-type', '').split(';')[0] != 'application/octet-stream':
        raise HTTPException(415, 'Use application/octet-stream for document bytes')
    return await database_call(guarded, ingest, identity(owner), filename, await request.body())


@router.get('/documents')
def documents(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    guarded(authorize, identity(owner))
    with Session() as session:
        statement = select(Document, Job.status).join(Job).where(Document.owner == owner, Document.expires_at > time.time())
        total = session.scalar(select(func.count()).select_from(statement.subquery()))
        items = [{'id': row.id, 'filename': row.filename, 'job_id': row.job_id, 'status': state,
                  'created_at': row.created_at, 'expires_at': row.expires_at, 'metadata': row.metadata_json}
                 for row, state in session.execute(statement.order_by(Document.created_at.desc()).offset(offset).limit(limit))]
        return {'items': items, 'total': total}


@router.delete('/documents/{identifier}')
def remove_document(identifier: str, owner: Owner):
    enabled()
    if not guarded(delete_document, identity(owner), identifier):
        raise HTTPException(404, 'Document not found')
    return {'deleted': True}


@router.patch('/documents/{identifier}/metadata')
def update_document_metadata(identifier: str, data: MetadataUpdate, owner: Owner):
    enabled()
    return guarded(annotate, identity(owner), identifier, data)


@router.post('/retrieval')
async def retrieval(data: RetrievalQuery, owner: Owner):
    enabled()
    try:
        return await retrieve(identity(owner), data)
    except AuthorizationDenied as exc:
        raise HTTPException(403, str(exc)) from None
    except ResourceExhausted as exc:
        raise HTTPException(409, str(exc)) from None
    except (ValueError, UnsupportedCapability):
        raise HTTPException(422, 'Invalid retrieval or embedding configuration') from None


@router.get('/tools')
def tools(owner: Owner):
    guarded(authorize, identity(owner))
    items = guarded(tool_registry)
    return {'items': items, 'total': len(items)}


@router.get('/mcp')
def connections(owner: Owner):
    guarded(authorize, identity(owner))
    items = [{'id': name, 'transport': config.get('transport'), 'approved': config.get('approved') is True,
              'tool_count': len(config.get('tools', {})), 'health': 'not_probed'}
             for name, config in settings().ai_mcp_servers.items()]
    return {'items': items, 'total': len(items)}


@router.post('/mcp/{server}/discover')
async def discover(server: str, owner: Admin):
    enabled()
    guarded(authorize, identity(owner))
    try:
        async with MCPClient(server) as client:
            return await client.discover()
    except (ValueError, UnsupportedCapability, AuthorizationDenied):
        raise HTTPException(422, 'Invalid or unsupported MCP discovery') from None
    except (httpx.HTTPError, TimeoutError, OSError):
        raise HTTPException(502, 'MCP connection unavailable') from None


class ToolArguments(Contract):
    arguments: dict = Field(default_factory=dict)


@router.post('/mcp/{server}/tools/{tool}')
async def execute_tool(server: str, tool: str, data: ToolArguments, owner: Owner):
    enabled()
    try:
        return await invoke(identity(owner), server, tool, data.arguments)
    except AuthorizationDenied as exc:
        raise HTTPException(403, str(exc)) from None
    except ResourceExhausted as exc:
        raise HTTPException(409, str(exc)) from None
    except (ValueError, UnsupportedCapability):
        raise HTTPException(422, 'Tool arguments, schema or protocol are unsupported') from None
    except (httpx.HTTPError, TimeoutError, OSError):
        raise HTTPException(502, 'MCP tool unavailable') from None


class Simulation(Contract):
    capability: str = Field(max_length=80)
    resource: str = Field('', max_length=200)


@router.post('/policy/simulate')
def policy_simulation(data: Simulation, owner: Owner):
    return asdict(guarded(simulate, identity(owner), data.capability, data.resource))


@router.get('/events')
def events(owner: Owner, offset: Offset = 0, limit: Limit = 25, task_id: str | None = None):
    guarded(authorize, identity(owner))
    with Session() as session:
        statement = select(Event).where(Event.owner == owner)
        if task_id:
            statement = statement.where(Event.task_id == task_id)
        return collection(session, statement.order_by(Event.created_at.desc(), Event.id), offset, limit)


@router.get('/budgets')
def budgets(owner: Owner, offset: Offset = 0, limit: Limit = 25):
    guarded(authorize, identity(owner))
    with Session() as session:
        result = collection(session, select(Budget).where(Budget.owner == owner).order_by(Budget.window.desc(), Budget.scope),
                            offset, limit)
        result['pending_reservations'] = session.scalar(select(func.count()).select_from(Reservation).where(
            Reservation.owner == owner, Reservation.status == 'pending'))
        result['operator_limits'] = settings().ai_infrastructure_limits
        return result


@router.get('/metrics')
def metrics(owner: Owner):
    guarded(authorize, identity(owner))
    with Session() as session:
        rows = list(session.scalars(select(Event).where(Event.owner == owner).order_by(Event.created_at.desc()).limit(1000)))
    counts = {}
    for row in rows:
        key = f'{row.kind}:{row.status}'
        counts[key] = counts.get(key, 0)+1
    return {'sample_limit': 1000, 'sample_size': len(rows), 'counts': counts,
            'latency_ms': sum(row.metrics.get('latency_ms', 0) for row in rows)}


@router.get('/metrics/prometheus', response_class=PlainTextResponse)
def prometheus(owner: Owner):
    data = metrics(owner)
    lines = ['# HELP adbot_ai_recent_events Events in a bounded workspace sample.', '# TYPE adbot_ai_recent_events gauge']
    for key, count in sorted(data['counts'].items()):
        kind, state = key.split(':', 1)
        lines.append(f'adbot_ai_recent_events{{operation="{kind}",status="{state}"}} {count}')
    return '\n'.join(lines)+'\n'
