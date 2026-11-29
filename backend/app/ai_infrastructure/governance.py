"""SQL-authoritative admission and current identity checks.

UPDATE the workspace first to serialize PostgreSQL and SQLite writers.
Redis never authorizes a request or owns a budget.
"""
import asyncio
import hashlib
import json
import math
import time
from contextvars import ContextVar
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from ..config import settings
from ..db import Job, Session, transaction
from .contracts import AuthorizationDenied, DIMENSIONS, ExecutionIdentity, ResourceExhausted, WorkspacePolicy
from .tables import Budget, Event, Record, Reservation, Workspace

identity_context = ContextVar('ai_execution_identity', default=None)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def locked_workspace(session, owner):
    found = session.execute(update(Workspace).where(Workspace.owner == owner).values(owner=owner)).rowcount
    if not found:
        try:
            with session.begin_nested():
                session.add(Workspace(owner=owner, revision=0, policy={}))
                session.flush()
        except IntegrityError:
            pass
        session.execute(update(Workspace).where(Workspace.owner == owner).values(owner=owner))
    return session.get(Workspace, owner, populate_existing=True)


def authorize(identity, session=None, *, allow_revoked=False):
    if not isinstance(identity, ExecutionIdentity) or not identity.owner:
        raise AuthorizationDenied('An authenticated execution identity is required')
    if identity.api_key:
        active = {hashlib.sha256(key.strip().encode()).hexdigest()
                  for key in settings().api_keys.split(',') if key.strip()}
        if identity.owner not in active:
            raise AuthorizationDenied('Workspace credential revoked')
    else:
        from .identity import check_current
        check_current(identity)
    if session is None:
        with Session() as own:
            return authorize(identity, own, allow_revoked=allow_revoked)
    row = session.get(Workspace, identity.owner)
    policy = WorkspacePolicy.model_validate(row.policy if row else {})
    if policy.revoked and not allow_revoked:
        raise AuthorizationDenied('Workspace access revoked')
    if identity.task_id:
        job = session.get(Job, identity.task_id, populate_existing=True)
        if (not job or job.owner != identity.owner or job.cancel_requested
                or job.status not in {'running', 'paused', 'waiting_user'}
                or identity.lease_token and (job.lease_token != identity.lease_token or job.lease_until <= time.time())):
            raise AuthorizationDenied('Task authorization or worker lease no longer valid')
    return (row.revision if row else 0), policy


def read_policy(identity):
    revision, policy = authorize(identity, allow_revoked=True)
    return {'revision': revision, 'policy': policy.model_dump(mode='json')}


def write_policy(identity, change):
    # Caller is the separate authenticated operator boundary, not a model.
    with transaction() as session:
        row = locked_workspace(session, identity.owner)
        authorize(identity, session, allow_revoked=True)
        if row.revision != change.expected_revision:
            raise ResourceExhausted('Configuration revision changed; reload before saving')
        limits = settings().ai_infrastructure_limits
        for values in [change.policy.daily_limits, change.policy.task_limits, *change.policy.model_daily_limits.values()]:
            if any(value > limits.get(key, 0) for key, value in values.items()):
                raise ValueError('Workspace limits exceed operator ceilings')
        if change.policy.concurrency > settings().ai_infrastructure_concurrency:
            raise ValueError('Workspace concurrency exceeds operator ceiling')
        row.revision += 1
        row.policy = change.policy.model_dump(mode='json')
        session.add(Record(owner=identity.owner, kind='policy', name='workspace', version=row.revision, value=row.policy))
        event(session, identity, 'configuration', 'saved', revision=row.revision)
        return {'revision': row.revision, 'policy': row.policy}


def event(session, identity, kind, status, model_id='', **metrics):
    allowed = {'latency_ms', 'tokens', 'requests', 'cost_microusd', 'revision', 'hits', 'misses', 'bytes',
               'chunks', 'candidates', 'profile_index', 'errors', 'avoided_requests',
               'estimated_saved_tokens', 'invalidations', 'circuit_open', 'quality_hint'}
    safe = {key: value for key, value in metrics.items() if key in allowed
            and type(value) in {int, float, bool} and math.isfinite(value) and abs(value) <= 10**18}
    session.add(Event(owner=identity.owner, task_id=identity.task_id, trace_id=identity.trace_id,
                      kind=kind, status=status, model_id=model_id, metrics=safe))


def log_event(identity, kind, status, model_id='', **metrics):
    with transaction() as session:
        event(session, identity, kind, status, model_id, **metrics)


def amounts_valid(amounts):
    if not amounts or set(amounts) - DIMENSIONS or any(type(n) is not int or n < 0 or n > 10**15 for n in amounts.values()):
        raise ValueError('Resource amounts must be bounded nonnegative integers')


def reserve(identity, amounts, model_id=''):
    amounts_valid(amounts)
    now, window = time.time(), int(time.time() // 86400)
    with transaction() as session:
        locked_workspace(session, identity.owner)
        _, policy = authorize(identity, session)
        if model_id and policy.allowed_models and model_id not in policy.allowed_models:
            raise AuthorizationDenied('Model excluded by workspace policy')
        if amounts.get('model_requests') or amounts.get('tool_calls'):
            fence = now - max(settings().ai_timeout_seconds, settings().ai_fallback_timeout_seconds) - 60
            inflight = session.scalar(select(func.count()).select_from(Reservation).where(
                Reservation.owner == identity.owner,
                (Reservation.status == 'pending') | ((Reservation.status == 'uncertain') & (Reservation.created_at > fence))))
            if inflight >= min(policy.concurrency, settings().ai_infrastructure_concurrency):
                raise ResourceExhausted('Workspace inference/tool concurrency exhausted')
        ceilings = settings().ai_infrastructure_limits
        scopes = [('workspace', window, {k: min(v, policy.daily_limits.get(k, v)) for k, v in ceilings.items()})]
        if identity.task_id:
            from .profiles import profile
            preset = profile(policy)
            scopes.append(('task:' + identity.task_id, 0,
                           {k: min(v, policy.task_limits.get(k, v), preset.get(k, v)) for k, v in ceilings.items()}))
        if model_id:
            model_limits = policy.model_daily_limits.get(model_id, {})
            scopes.append(('model:' + model_id, window, {k: min(v, model_limits.get(k, v)) for k, v in ceilings.items()}))
        accounts = []
        for scope, period, limits in scopes:
            key = digest([identity.owner, scope, period])
            row = session.get(Budget, key)
            if row is None:
                row = Budget(key=key, owner=identity.owner, scope=scope, window=period, used={})
                session.add(row)
            if any(row.used.get(k, 0) + n > limits.get(k, 0) for k, n in amounts.items()):
                raise ResourceExhausted('Aggregate resource budget exhausted')
            row.used = {**row.used, **{k: row.used.get(k, 0) + n for k, n in amounts.items()}}
            accounts.append(key)
        receipt = Reservation(owner=identity.owner, task_id=identity.task_id, model_id=model_id,
                              accounts=accounts, amounts=amounts, status='pending')
        session.add(receipt)
        session.flush()
        return receipt.id


def settle(identity, receipt_id, actual=None, *, dispatched=True):
    """Unknown outcomes retain charges. Only never-dispatched work is refundable."""
    if actual is not None:
        amounts_valid(actual)
    with transaction() as session:
        locked_workspace(session, identity.owner)
        row = session.get(Reservation, receipt_id, populate_existing=True)
        if not row or row.owner != identity.owner:
            raise AuthorizationDenied('Reservation not found')
        if row.status != 'pending':
            return
        keys = set(row.amounts) | set(actual or {})
        delta = {k: (-row.amounts.get(k, 0) if not dispatched
                     else max(0, (actual or {}).get(k, row.amounts.get(k, 0)) - row.amounts.get(k, 0))) for k in keys}
        for key in row.accounts:
            account = session.get(Budget, key)
            if account is None:
                raise RuntimeError('Missing authoritative budget account')
            account.used = {**account.used, **{k: max(0, account.used.get(k, 0) + n) for k, n in delta.items()}}
        row.status = 'settled' if actual is not None else 'uncertain' if dispatched else 'released'
        row.amounts = {k: row.amounts.get(k, 0) + delta[k] for k in keys}


async def reserve_async(identity, amounts, model_id=''):
    from ..concurrency import database_call
    operation = asyncio.create_task(database_call(reserve, identity, amounts, model_id))
    try:
        return await asyncio.shield(operation)
    except asyncio.CancelledError:
        receipt = await operation
        await database_call(settle, identity, receipt, None, dispatched=False)
        raise


def consume(identity, dimension, count=1):
    receipt = reserve(identity, {dimension: count})
    settle(identity, receipt, {dimension: count})
    return receipt


async def admit_current(dimension, count=1):
    if settings().ai_infrastructure_enabled:
        from ..concurrency import database_call
        await database_call(consume, identity_context.get(), dimension, count)


def stream_authorized(owner):
    if not settings().ai_infrastructure_enabled:
        return True
    try:
        authorize(identity_context.get() or ExecutionIdentity(owner))
        return True
    except AuthorizationDenied:
        return False
