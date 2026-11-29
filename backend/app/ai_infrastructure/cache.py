"""Bounded exact JSON cache: L1 memory, optional L2 Redis, L3 SQL.

Every tier is fenced by current SQL authorization epochs and an HMAC covering
owner, request fingerprint, expiration and content. Model answers are not cached.
"""
import asyncio
import copy
import hashlib
import hmac
import json
import time
from collections import OrderedDict
from threading import Lock
from sqlalchemy import delete, update
from ..concurrency import database_call
from ..config import settings
from ..db import Lease, Session, transaction, uid
from ..jobs import acquire
from .contracts import ExecutionIdentity
from .governance import authorize, digest, event, identity_context, locked_workspace, log_event
from .tables import CacheEntry

_L1, _L1_LOCK = OrderedDict(), Lock()
MAX_ENTRY, MAX_LOCAL, SLOTS = 128000, 8000000, 256


def signature(value):
    material = settings().session_encryption_key.get_secret_value() or settings().api_keys
    raw = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode()
    return hmac.new(material.encode(), raw, hashlib.sha256).hexdigest()


def local_get(key):
    with _L1_LOCK:
        item = _L1.get(key)
        if item:
            _L1.move_to_end(key)
        return item


def local_put(key, value):
    size = len(json.dumps(value, ensure_ascii=True, allow_nan=False).encode())
    if size > MAX_ENTRY:
        return
    with _L1_LOCK:
        _L1[key] = value
        _L1.move_to_end(key)
        while len(_L1) > 128 or sum(len(json.dumps(v).encode()) for v in _L1.values()) > MAX_LOCAL:
            _L1.popitem(last=False)


class Cache:
    def __init__(self, owner, scope, metrics, redis=None):
        current = identity_context.get()
        self.identity = current if current and current.owner == owner else ExecutionIdentity(owner)
        self.scope, self.metrics, self.redis = scope, metrics, redis

    def address(self, kind, key, epoch):
        fingerprint = digest([1, self.identity.owner, self.scope, kind, key, epoch])
        return digest([self.identity.owner, int(fingerprint[:8], 16) % SLOTS]), fingerprint

    def valid(self, value, fingerprint, epoch, max_age):
        try:
            return (value['fingerprint'] == fingerprint and value['epoch'] == epoch
                    and value['owner'] == self.identity.owner
                    and hmac.compare_digest(value['hash'], signature({k: v for k, v in value.items() if k != 'hash'}))
                    and 0 <= time.time()-value['stored'] < max_age and time.time() < value['expires'])
        except (KeyError, TypeError, ValueError, OverflowError):
            return False

    def persistent_get(self, key):
        with Session() as session:
            row = session.get(CacheEntry, key)
            return ({'owner': row.owner, 'epoch': row.epoch, 'fingerprint': row.fingerprint,
                     'hash': row.content_hash, 'value': row.value, 'stored': row.stored_at,
                     'expires': row.expires_at} if row else None)

    async def get(self, kind, key, max_age):
        epoch, policy = await database_call(authorize, self.identity)
        if not policy.cache_enabled or max_age <= 0:
            return None
        max_age = min(max_age, policy.cache_ttl_seconds)
        address, fingerprint = self.address(kind, key, epoch)
        value, tier = local_get(address), 'l1'
        if not value or not self.valid(value, fingerprint, epoch, max_age):
            value = None
            if self.redis:
                try:
                    async with asyncio.timeout(.5):
                        raw = await self.redis.get('adbot:ai-cache:v1:' + address)
                    if raw and len(raw) <= MAX_ENTRY:
                        value, tier = json.loads(raw), 'l2'
                except Exception:
                    self.metrics['cache_redis_errors'] = self.metrics.get('cache_redis_errors', 0)+1
            if not value or not self.valid(value, fingerprint, epoch, max_age):
                value, tier = await database_call(self.persistent_get, address), 'l3'
        current, _ = await database_call(authorize, self.identity)
        if current != epoch or not value or not self.valid(value, fingerprint, epoch, max_age):
            self.metrics['cache_misses'] = self.metrics.get('cache_misses', 0)+1
            await database_call(log_event, self.identity, 'cache', 'miss', misses=1)
            return None
        local_put(address, value)
        self.metrics['cache_'+tier+'_hits'] = self.metrics.get('cache_'+tier+'_hits', 0)+1
        await database_call(log_event, self.identity, 'cache', tier+'_hit', hits=1, avoided_requests=1,
                            estimated_saved_tokens=0)
        return copy.deepcopy(value['value']), value['stored']

    def persist(self, key, value):
        with transaction() as session:
            workspace = locked_workspace(session, self.identity.owner)
            authorize(self.identity, session)
            if workspace.revision != value['epoch']:
                return False
            row = session.get(CacheEntry, key)
            if row is None:
                row = CacheEntry(key=key)
                session.add(row)
            row.owner, row.epoch, row.fingerprint = value['owner'], value['epoch'], value['fingerprint']
            row.content_hash, row.value = value['hash'], value['value']
            row.stored_at, row.expires_at = value['stored'], value['expires']
            event(session, self.identity, 'cache', 'stored', bytes=len(json.dumps(value).encode()))
            return True

    async def put(self, kind, key, value, ttl):
        epoch, policy = await database_call(authorize, self.identity)
        ttl = min(ttl, policy.cache_ttl_seconds, 3600)
        if not policy.cache_enabled or ttl <= 0:
            return
        address, fingerprint = self.address(kind, key, epoch)
        record = {'owner': self.identity.owner, 'epoch': epoch, 'fingerprint': fingerprint,
                  'value': copy.deepcopy(value), 'stored': time.time(), 'expires': time.time()+ttl}
        record['hash'] = signature(record)
        raw = json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode()
        if len(raw) > MAX_ENTRY or not await database_call(self.persist, address, record):
            return
        local_put(address, record)
        if self.redis:
            try:
                async with asyncio.timeout(.5):
                    await self.redis.set('adbot:ai-cache:v1:'+address, raw, ex=max(1, int(ttl)))
            except Exception:
                self.metrics['cache_redis_errors'] = self.metrics.get('cache_redis_errors', 0)+1

    async def discard(self, kind, key):
        epoch, _ = await database_call(authorize, self.identity)
        address, _ = self.address(kind, key, epoch)
        with _L1_LOCK:
            _L1.pop(address, None)
        def remove():
            with transaction() as session:
                locked_workspace(session, self.identity.owner)
                authorize(self.identity, session)
                session.execute(delete(CacheEntry).where(CacheEntry.key == address, CacheEntry.owner == self.identity.owner))
        await database_call(remove)
        if self.redis:
            try:
                await asyncio.wait_for(self.redis.delete('adbot:ai-cache:v1:'+address), .5)
            except Exception:
                pass

    async def get_or_compute(self, kind, key, max_age, compute):
        cached = await self.get(kind, key, max_age)
        if cached:
            return cached[0]
        token = uid()
        epoch, _ = await database_call(authorize, self.identity)
        address, _ = self.address(kind, key, epoch)
        name = 'ai-cache:'+address
        def claim():
            with transaction() as session:
                return acquire(session, name, token, time.time())
        if not await database_call(claim):
            for _ in range(10):
                await asyncio.sleep(.1)
                cached = await self.get(kind, key, max_age)
                if cached:
                    return cached[0]
            raise TimeoutError('Matching cache fill is already in progress')
        try:
            async with asyncio.timeout(20):
                value = await compute()
            current, _ = await database_call(authorize, self.identity)
            if current == epoch:
                await self.put(kind, key, value, max_age)
            return value
        finally:
            def release():
                with transaction() as session:
                    session.execute(update(Lease).where(Lease.name == name, Lease.token == token).values(expires_at=0))
            await database_call(release)


def invalidate(identity):
    with transaction() as session:
        row = locked_workspace(session, identity.owner)
        authorize(identity, session)
        row.revision += 1
        session.execute(delete(CacheEntry).where(CacheEntry.owner == identity.owner))
        event(session, identity, 'cache', 'invalidated', invalidations=1, revision=row.revision)
        return {'revision': row.revision}
