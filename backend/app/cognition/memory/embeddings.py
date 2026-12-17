"""Optional configured model embeddings; native outbound policy and bounded I/O.

No network request unless the operator enables the embedding provider. Groq can
still classify/synthesize through native ModelClient; its embeddings are not assumed.
"""
import hashlib
import json

from sqlalchemy import exists, select

from ...concurrency import database_call
from ...config import settings
from ...db import AgentTask, Job, MemoryEmbedding, MemoryEntry, MemoryPolicy, Session, transaction
from ...outbound import model_clients
from .service import Scope, attach_embedding, best_effort, context, guard, policy, safe, vector_values


def provider():
    cfg = settings()
    if cfg.memory_embedding_provider == "local":
        if cfg.ai_provider == "local":
            return cfg.ai_base_url, cfg.ai_api_key, cfg.memory_embedding_model
        return cfg.ai_fallback_base_url, cfg.ai_fallback_api_key, cfg.memory_embedding_model
    if cfg.memory_embedding_provider == "openai_compatible":
        return cfg.ai_base_url, cfg.ai_api_key, cfg.memory_embedding_model
    return None


def space():
    p = provider()
    if not p:
        return ""
    cfg = settings()
    return hashlib.sha256(json.dumps([p[0], p[2], cfg.memory_embedding_revision, cfg.memory_embedding_dimensions]).encode()).hexdigest()


async def embed(texts):
    cfg = settings()
    p = provider()
    if not p or not cfg.memory_enabled or not cfg.memory_vector_enabled or not p[2]:
        return None
    if not texts or len(texts) > cfg.memory_embedding_batch_size or sum(len(t.encode()) for t in texts) > 64000:
        raise ValueError("Embedding input budget exceeded")
    for value in texts:
        safe(value)
    # Reuse the existing configured AI endpoint, key and outbound policy. Do not
    # introduce another destination supplied by user text or memory metadata.
    async with model_clients([p], provider_locality=[cfg.memory_embedding_provider == "local"], timeout=cfg.memory_embedding_timeout, trust_env=False, follow_redirects=False) as clients:
        async with clients[0].stream("POST", p[0].rstrip("/") + "/embeddings",
            headers={"Authorization": "Bearer " + p[1].get_secret_value()} if p[1].get_secret_value() else {},
            json={"model": p[2], "input": texts, "encoding_format": "float"}) as response:
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > 2_000_000:
                    raise ValueError("Embedding response budget exceeded")
    data = json.loads(body)
    rows = data.get("data", [])
    if len(rows) != len(texts) or {r.get("index") for r in rows} != set(range(len(texts))):
        raise ValueError("Embedding batch index mismatch")
    result = [r["embedding"] for r in sorted(rows, key=lambda r: r["index"])]
    for values in result:
        vector_values(values, cfg.memory_embedding_dimensions)
    return result


def pending():
    cfg = settings()
    with Session() as session:
        import time
        q = select(MemoryEntry).join(MemoryPolicy, MemoryPolicy.owner == MemoryEntry.owner).where(
            MemoryPolicy.enabled.is_(True), MemoryEntry.state.in_(["active", "disputed"]), MemoryEntry.expires_at > time.time(),
            ~exists().where(MemoryEmbedding.memory_id == MemoryEntry.id, MemoryEmbedding.model == space(),
                            MemoryEmbedding.revision == MemoryEntry.revision))
        return [(Scope(r.owner, r.namespace, r.task_id, r.agent_id), r.id, r.revision, r.content)
                for r in session.scalars(q.order_by(MemoryEntry.created_at, MemoryEntry.id).limit(cfg.memory_embedding_batch_size))]


def persist(rows, vectors, model):
    with transaction() as session:
        for (scope, identifier, revision, _), values in sorted(zip(rows, vectors), key=lambda pair: pair[0][0].owner):
            # Deletes/corrections fence the response; nothing is reinserted by ID.
            best_effort(attach_embedding, session, scope, identifier, revision, model, values)


async def index_batch():
    cfg = settings()
    if not cfg.memory_enabled or not cfg.memory_vector_enabled or not provider():
        return {"indexed": 0}
    rows = await database_call(pending)
    if not rows:
        return {"indexed": 0}
    model = space()
    # Deduplicate within a scope only, and attach responses only to the
    # independently rechecked revisions. No cross-workspace cache is retained.
    positions = {}
    indices = [positions.setdefault((scope, content), len(positions)) for scope, _, _, content in rows]
    result = await embed([content for scope, content in positions])
    if result is None or model != space():
        return {"indexed": 0}
    await database_call(persist, rows, [result[i] for i in indices], model)
    return {"attempted": len(rows), "embedded": len(positions)}


def _may_recall(session, scope):
    """A resumed worker's cached options cannot establish current consent."""
    if scope.task_id is None:
        return scope.namespace == "workspace"  # research has no agent options
    if not settings().agent_memory_enabled:
        return False
    options = session.scalar(select(AgentTask.options).join(Job, Job.id == AgentTask.job_id).where(
        Job.id == scope.task_id, Job.owner == scope.owner, Job.website_id == scope.namespace,
        Job.job_type == "agent", Job.status == "running", Job.cancel_requested.is_(False),
        Job.pause_requested.is_(False)))
    return isinstance(options, dict) and options.get("memory_enabled") is True


def _may_embed(scope):
    # Opt-out must take effect before sending an objective to a provider.
    with transaction() as session:
        guard(session, scope)
        return _may_recall(session, scope) and policy(session, scope.owner).enabled


async def recall(owner, namespace, objective, task_id=None, budget=None, *, cache=None):
    cfg = settings()
    if not cfg.memory_enabled or not cfg.memory_context_tokens or (budget is not None and budget <= 0):
        return {"items": [], "tokens_upper_bound": 0}
    scope = Scope(owner, namespace, task_id)
    values, model = None, None
    from ...research.ranking import tokens
    if cfg.memory_vector_enabled and provider() and len(tokens(objective[:2000])) >= 3:
        try:
            # Runner-local and never checkpointed. Refresh the eligible rows on
            # every decision, including after a correction or retention change.
            if not await database_call(_may_embed, scope):
                return {"items": [], "tokens_upper_bound": 0}
            model = space()
            key = (owner, namespace, task_id, model, objective[:2000])
            values = cache.get(key) if cache is not None else None
            if values is None:
                result = await embed([objective[:2000]])
                if result and model == space():
                    values = result[0]
                    if cache is not None:
                        cache.clear()
                        cache[key] = values
        except Exception:
            # Embedding failures must never block a native task. No user content
            # or provider response is written to logs.
            import logging
            logging.getLogger(__name__).warning("memory_embedding_unavailable")
    def authorized_context(session):
        # Embedding I/O can outlive the permission checked before dispatch.
        # This also covers lexical-only recall and the provider failure path.
        if _may_recall(session, scope):
            return context(session, scope, objective, budget, embedding=values, model=model)

    def read():
        with transaction() as session:
            return best_effort(authorized_context, session) or {"items": [], "tokens_upper_bound": 0}
    return await database_call(read)
