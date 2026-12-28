"""Transactional ingestion, scoped hybrid retrieval, temporal facts and lifecycle.

All callers supply authenticated owner scope. No network or LLM operations here.
Memory is untrusted historical data; it never authorizes an action.
"""
import hashlib
import json
import logging
import math
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import Integer, Text, and_, delete, func, or_, select, text, tuple_, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased

from ...config import settings
from ...db import (AgentTask, Job, MemoryEmbedding, MemoryEntry, MemoryLink, MemoryPolicy,
                   MemoryTombstone, MemoryVersion, ResearchConversation, SkillRevision, Website)
from ...research.ranking import tokens
from .attribution import relevant, targets
from .relevance import WARNING, Terms, context_identity, pack, subjects
from .schemas import Candidate, NativeEpisode, Search
from .screening import safe

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Scope:
    owner: str
    namespace: str = "workspace"
    task_id: str | None = None
    agent_id: str = ""

    def __post_init__(self):
        if not self.owner or not self.namespace:
            raise ValueError("Authenticated memory scope required")


def guard(session, scope):
    if scope.namespace != "workspace":
        site = session.scalar(select(Website.id).where(Website.id == scope.namespace, Website.owner == scope.owner))
        if not site:
            raise HTTPException(404, "Memory namespace not found")
    if scope.task_id:
        job = session.scalar(select(Job).where(Job.id == scope.task_id, Job.owner == scope.owner))
        if not job or (scope.namespace != "workspace" and job.website_id != scope.namespace):
            raise HTTPException(404, "Memory task not found")


def agent_recall_allowed(session, scope, lease_token=None):
    """Only the current running agent can reuse an explicit task opt-in."""
    if not scope.task_id or not settings().agent_memory_enabled:
        return False
    query = select(AgentTask.options).join(Job, Job.id == AgentTask.job_id).join(
        Website, Website.id == Job.website_id).where(
        Website.owner == scope.owner,
        Job.id == scope.task_id, Job.owner == scope.owner, Job.website_id == scope.namespace,
        Job.job_type == "agent", Job.status == "running", Job.cancel_requested.is_(False),
        Job.pause_requested.is_(False), Job.lease_until > time.time(), Job.lease_token.is_not(None))
    if lease_token is not None:
        query = query.where(Job.lease_token == lease_token)
    options = session.scalar(query)
    return isinstance(options, dict) and options.get("memory_enabled") is True


def policy(session, owner, lock=False):
    """A stable owner row serializes ingestion, quota checks and lifecycle writes."""
    # Cross-process INSERT ON CONFLICT; no process-local mutex is authoritative.
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    session.execute(insert(MemoryPolicy).values(owner=owner, enabled=True, retention_days=settings().retention_days,
                                               revision=1, updated_at=time.time()).on_conflict_do_nothing())
    if lock and dialect == "sqlite":
        session.execute(update(MemoryPolicy).where(MemoryPolicy.owner == owner).values(revision=MemoryPolicy.revision))
    q = select(MemoryPolicy).where(MemoryPolicy.owner == owner)
    return session.scalar(q.with_for_update() if lock else q)


def normalize(value):
    return " ".join(value.casefold().split())


def digest(candidate):
    # Include scope, exact values, contexts and dates: changes are not duplicates.
    values = candidate.model_dump(exclude={"importance", "confidence", "ttl_days"})
    values["content"] = " ".join(candidate.content.split())
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def source_key(owner, job_id):
    return hashlib.sha256(json.dumps([owner, "forgotten-source", job_id]).encode()).hexdigest()


def suppression_key(owner, namespace, content):
    # Owner-specific fingerprint prevents re-ingestion of the same forgotten
    # content from stale/new task wrappers. No deleted content is retained.
    return hashlib.sha256(json.dumps([owner, namespace, " ".join(content.split())]).encode()).hexdigest()


def visible(scope):
    return and_(MemoryEntry.owner == scope.owner, MemoryEntry.namespace == scope.namespace,
                or_(MemoryEntry.access == "workspace",
                    and_(MemoryEntry.access == "task", MemoryEntry.task_id == scope.task_id) if scope.task_id else text("false"),
                    and_(MemoryEntry.access == "private", MemoryEntry.agent_id == scope.agent_id) if scope.agent_id else text("false")))


def public(entry):
    return {key: getattr(entry, key) for key in (
        "id", "namespace", "access", "category", "kind", "state", "sensitivity", "content", "provenance", "properties",
        "subject", "predicate", "object", "confidence", "importance", "created_at", "updated_at", "last_accessed_at",
        "valid_from", "valid_until", "expires_at", "retrieval_count", "usefulness", "revision", "source_job_id", "conversation_id")}


def version(session, entry, reason):
    session.add(MemoryVersion(memory_id=entry.id, revision=entry.revision, snapshot=public(entry), reason=reason))


def entry_for(session, scope, identifier):
    guard(session, scope)
    row = session.scalar(select(MemoryEntry).where(visible(scope), MemoryEntry.id == identifier))
    if not row:
        raise HTTPException(404, "Memory not found")
    return row


def storage_usage(session, owner):
    current = session.scalar(select(func.coalesce(func.sum(MemoryEntry.size_bytes), 0)).where(MemoryEntry.owner == owner))
    length = func.octet_length if session.get_bind().dialect.name == "postgresql" else func.length
    versions = session.scalar(select(func.coalesce(func.sum(length(MemoryVersion.snapshot.cast(Text))), 0))
        .join(MemoryEntry, MemoryEntry.id == MemoryVersion.memory_id).where(MemoryEntry.owner == owner))
    vectors = session.scalar(select(func.coalesce(func.sum(length(MemoryEmbedding.vector_text)), 0))
        .join(MemoryEntry, MemoryEntry.id == MemoryEmbedding.memory_id).where(MemoryEntry.owner == owner))
    skills = session.scalar(select(func.coalesce(func.sum(SkillRevision.size_bytes), 0)).where(SkillRevision.owner == owner))
    return current + versions + vectors + skills


def enforce_quota(session, owner):
    session.flush()
    if storage_usage(session, owner) > settings().memory_max_bytes:
        raise ValueError("Memory workspace storage quota exceeded")


# Conflict checks are write integrity constraints. The retrieval candidate
# setting must never decide how many existing facts can be contradicted.
MAX_CONFLICT_PEERS = 256
_Hint = aliased(MemoryEntry, name="selected_hint")


def _peers(row, now):
    return and_(
        MemoryEntry.owner == row.owner, MemoryEntry.namespace == row.namespace,
        MemoryEntry.access == row.access, MemoryEntry.agent_id == row.agent_id,
        MemoryEntry.task_id.is_not_distinct_from(row.task_id), MemoryEntry.subject == row.subject,
        MemoryEntry.predicate == row.predicate, MemoryEntry.object != row.object,
        MemoryEntry.state.in_(["active", "disputed"]), MemoryEntry.expires_at > now,
    )


def _conflicts(session, row, now):
    if not row.subject or row.state != "active":
        return []
    query = select(MemoryEntry).where(
        _peers(row, now), or_(MemoryEntry.valid_until.is_(None), MemoryEntry.valid_until > row.valid_from))
    if row.valid_until is not None:
        query = query.where(MemoryEntry.valid_from < row.valid_until)
    peers = session.scalars(query.order_by(MemoryEntry.id).limit(MAX_CONFLICT_PEERS + 1)).all()
    if len(peers) > MAX_CONFLICT_PEERS:
        # Reject before writing any part of the new fact. Silently dropping
        # one peer would leave a disputed observation available to an agent.
        raise ValueError("Too many overlapping alternatives for bounded memory reconciliation")
    return [old for old in peers if old.properties == row.properties]


def uncontested(session, rows, now):
    """Recheck active graph hints from older backups with incomplete links."""
    graph_rows = [row for row in rows if row.subject]
    if not graph_rows:
        return rows
    # One indexed self-join over the already authorized IDs avoids building
    # a separate predicate tree and loading entire records for every hint.
    properties = {row.id: row.properties for row in graph_rows}
    alternatives = session.execute(select(_Hint.id, MemoryEntry.properties).join_from(
        _Hint, MemoryEntry, _peers(_Hint, now)
    ).where(
        _Hint.owner == graph_rows[0].owner, _Hint.namespace == graph_rows[0].namespace,
        _Hint.id.in_(list(properties)), MemoryEntry.valid_from <= now,
        or_(MemoryEntry.valid_until.is_(None), MemoryEntry.valid_until > now),
    ).limit(MAX_CONFLICT_PEERS + 1)).all()
    if len(alternatives) > MAX_CONFLICT_PEERS:
        return [row for row in rows if not row.subject]

    disputed = {identifier for identifier, other in alternatives if other == properties[identifier]}
    return [row for row in rows if row.id not in disputed]


def ingest(session, owner, candidate, *, trusted=False, expiry_limit=None):
    candidate = Candidate.model_validate(candidate)
    scope = Scope(owner, candidate.namespace, candidate.task_id, candidate.agent_id)
    guard(session, scope)
    cfg = settings()
    p = policy(session, owner, lock=True)
    if not cfg.memory_enabled or not p.enabled:
        return None
    candidate = candidate.model_copy(update={"subject": normalize(candidate.subject), "predicate": normalize(candidate.predicate)})
    values = candidate.model_dump(mode="json")
    safe(values)
    if candidate.kind != "user" and not trusted:
        raise ValueError("External observations must enter through an authorized task")
    if any(source.type != candidate.kind for source in candidate.provenance):
        raise ValueError("Provenance kind mismatch")
    for source in candidate.provenance:
        if candidate.kind == "research" and (
                not source.evidence_ids or any(not item.strip() for item in source.evidence_ids)
                or len(set(source.evidence_ids)) != len(source.evidence_ids)):
            raise ValueError("Research memory requires unambiguous evidence references")
        parsed = urlsplit(source.reference)
        if source.reference.startswith("task:"):
            if not candidate.source_job_id or source.reference != f"task:{candidate.source_job_id}" or not trusted:
                raise ValueError("Unbound task provenance")
            continue
        if parsed.scheme and (parsed.scheme not in {"https", "http"} or parsed.username or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("Unsafe provenance URL")
    if candidate.source_job_id:
        job = session.scalar(select(Job).where(Job.id == candidate.source_job_id, Job.owner == owner))
        if not job or (candidate.namespace != "workspace" and job.website_id != candidate.namespace):
            raise ValueError("Invalid source task")
    if candidate.conversation_id and not session.scalar(select(ResearchConversation.id).where(
            ResearchConversation.id == candidate.conversation_id, ResearchConversation.owner == owner)):
        raise ValueError("Invalid conversation")
    if candidate.importance < cfg.memory_ingestion_threshold:
        return None
    key = digest(candidate)
    if (session.get(MemoryTombstone, (owner, key))
            or session.get(MemoryTombstone, (owner, suppression_key(owner, candidate.namespace, candidate.content)))
            or (candidate.source_job_id and session.get(MemoryTombstone, (owner, source_key(owner, candidate.source_job_id))))):
        return None
    prior = session.scalar(select(MemoryEntry).where(MemoryEntry.owner == owner, MemoryEntry.dedupe_key == key))
    if prior:
        return prior
    size = len(json.dumps(values).encode())
    count, used = session.execute(select(func.count(), func.coalesce(func.sum(MemoryEntry.size_bytes), 0)).where(
        MemoryEntry.owner == owner)).one()
    if count >= cfg.memory_max_records or used + size > cfg.memory_max_bytes:
        raise ValueError("Memory workspace quota exceeded")
    now = time.time()
    ttl = min(p.retention_days, candidate.ttl_days or p.retention_days)
    if candidate.category == "working":
        ttl = min(ttl, 1)
    expires = now + ttl * 86400
    if expiry_limit is not None:
        if not math.isfinite(expiry_limit) or expiry_limit <= now:
            return None
        expires = min(expires, expiry_limit)
    start = candidate.valid_from if candidate.valid_from is not None else now
    if candidate.valid_until is not None and candidate.valid_until <= start:
        raise ValueError("Invalid temporal interval")
    row = MemoryEntry(**{k: v for k, v in values.items() if k not in {"ttl_days", "valid_from", "provenance", "confidence"}},
                      owner=owner, provenance=[p.model_dump() for p in candidate.provenance],
                      # Match the tokenizer's Unicode casefold in the search-only
                      # representation. Keep displayed content and units untouched.
                      search_text=" ".join((candidate.content, candidate.subject,
                                            candidate.predicate, candidate.object)).casefold(),
                      dedupe_key=key, size_bytes=size, valid_from=start,
                      expires_at=expires, state="candidate" if candidate.kind == "inference" else "active",
                      reliability={"user": .8, "research": .7, "observation": .6, "inference": .2}[candidate.kind],
                      confidence=min(candidate.confidence, .4) if candidate.kind == "inference" else candidate.confidence)
    # confidence is set explicitly above rather than accepting a verification label.
    conflicts = _conflicts(session, row, now)
    session.add(row)
    session.flush()
    for old in conflicts:
        row.state = "disputed"
        old.state = "disputed"
        old.revision += 1
        old.updated_at = now
        version(session, old, "Conflicting temporal fact; alternatives preserved")
        session.add(MemoryLink(source_id=row.id, target_id=old.id, relation="contradicts"))
    version(session, row, "Explicit user input" if candidate.kind == "user" else "Authorized task observation")
    enforce_quota(session, owner)
    return row


def correct(session, scope, identifier, change):
    policy(session, scope.owner, lock=True)
    row = entry_for(session, scope, identifier)
    if row.revision != change.revision:
        raise HTTPException(409, "Memory changed; reload before correcting")
    safe(change.model_dump())
    if row.kind != "user":
        raise HTTPException(409, "External facts require new evidence; correction cannot verify them")
    if row.subject and change.object is None:
        raise ValueError("A graph correction requires the corrected object")
    now = time.time()
    if row.state not in {"active", "disputed", "consolidated"} or row.expires_at <= now:
        raise HTTPException(409, "Memory expired or was replaced; reload before correcting")
    # Split a current interval at the correction. For a future or entirely
    # historical assertion, replace that interval without moving it to today.
    split = row.valid_from < now and (row.valid_until is None or now < row.valid_until)
    replacement = Candidate(category=row.category, kind="user", content=change.content,
                            namespace=row.namespace, access=row.access, agent_id=row.agent_id, task_id=row.task_id,
                            source_job_id=row.source_job_id, conversation_id=row.conversation_id,
                            subject=row.subject, predicate=row.predicate, object=change.object or row.object,
                            properties=row.properties, confidence=row.confidence, importance=row.importance,
                            provenance=[{"type": "user", "reference": f"explicit correction of {row.id}"}],
                            valid_from=now if split else row.valid_from, valid_until=row.valid_until)
    # A rejected replacement must leave the original intact even when the
    # caller catches a validation error inside a larger transaction.
    with session.begin_nested():
        if split:
            row.valid_until, row.state = now, "superseded"
        else:
            row.state = "archived"
        row.updated_at = now
        new = ingest(session, scope.owner, replacement, expiry_limit=row.expires_at)
        if new is None:
            raise HTTPException(409, "Memory ingestion is disabled or correction was deleted")
        row.revision += 1
        version(session, row, change.reason)
        session.add(MemoryLink(source_id=new.id, target_id=row.id, relation="supersedes"))
        session.add(MemoryLink(source_id=new.id, target_id=row.id, relation="derived_from"))
        enforce_quota(session, scope.owner)
    return new


def eligible(scope, query, now):
    at = query.at if query.at is not None else now
    start, end, state = MemoryEntry.valid_from, MemoryEntry.valid_until, MemoryEntry.state
    if query.known_at is not None:
        # Choose the latest recorded version at transaction time BEFORE applying
        # real-world validity. A later correction cannot erase prior knowledge.
        def field(name, numeric=False):
            value = MemoryVersion.snapshot[name].as_float() if numeric else MemoryVersion.snapshot[name].as_string()
            return select(value).where(MemoryVersion.memory_id == MemoryEntry.id,
                MemoryVersion.recorded_at <= query.known_at).order_by(MemoryVersion.revision.desc()).limit(1).correlate(MemoryEntry).scalar_subquery()
        start, end, state = field("valid_from", True), field("valid_until", True), field("state")
    states = state.in_(["active", "disputed", "consolidated"])
    if query.at is not None:
        # Before the last contributing source became valid, show the dated
        # originals. Never attribute the earlier fact to the later source.
        future_summary = select(MemoryLink.id).join(_Hint, _Hint.id == MemoryLink.source_id).where(
            MemoryLink.target_id == MemoryEntry.id, MemoryLink.relation == "derived_from",
            _Hint.owner == scope.owner, _Hint.namespace == scope.namespace, _Hint.valid_from > at)
        if query.known_at is not None:
            future_summary = future_summary.where(MemoryLink.created_at <= query.known_at)
        states = or_(states, state == "superseded", and_(state == "archived", future_summary.exists()))
    return and_(visible(scope), MemoryEntry.expires_at > now, start <= at,
                or_(end.is_(None), end > at), states)


def pgvector_available(session):
    return session.get_bind().dialect.name == "postgresql" and bool(session.scalar(text(
        "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")))


def vector_values(values, dimensions):
    if len(values) != dimensions or any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) for v in values):
        raise ValueError("Embedding dimension or numeric mismatch")
    if not any(values):
        raise ValueError("Zero embedding")
    return json.dumps(values, separators=(",", ":"))


def ordinary_context():
    """Strategy comparisons are available only to the reviewed ordering path and owner."""
    return MemoryEntry.properties["reading_comparison"].as_string().is_(None)


def attach_embedding(session, scope, identifier, revision, model, values):
    if not settings().memory_enabled or not policy(session, scope.owner, lock=True).enabled:
        raise ValueError("Memory ingestion disabled")
    row = entry_for(session, scope, identifier)
    if (row.state not in {"active", "disputed"} or row.expires_at <= time.time()
            or "reading_comparison" in row.properties):
        raise ValueError("Memory no longer eligible")
    if row.revision != revision:
        raise HTTPException(409, "Memory changed during embedding")
    if not model or len(model) > 200:
        raise ValueError("Embedding model/version required")
    encoded = vector_values(values, settings().memory_embedding_dimensions)
    old = session.get(MemoryEmbedding, (identifier, model))
    if old:
        old.vector_text, old.revision, old.dimensions = encoded, revision, len(values)
    else:
        session.add(MemoryEmbedding(memory_id=identifier, model=model, revision=revision, dimensions=len(values), vector_text=encoded))
    enforce_quota(session, scope.owner)


def retrieve(session, scope, query, *, embedding=None, model=None, for_context=False):
    guard(session, scope)
    cfg = settings()
    started = time.perf_counter()
    if not cfg.memory_enabled or not policy(session, scope.owner).enabled:
        return {"items": [], "metrics": {"disabled": True}}
    now = time.time()
    where = eligible(scope, query, now)
    if for_context:
        where = and_(where, MemoryEntry.state == "active", ordinary_context())
    if query.category:
        where = and_(where, MemoryEntry.category == query.category)
    terms = Terms.parse(query.query)
    q = terms.words
    if not q:
        return {"items": [], "metrics": {"retrieval_ms": 0}}
    cap = cfg.memory_candidates
    base = select(MemoryEntry).where(where)
    # Whole-token eligibility must precede the ceiling. Otherwise enough
    # substring collisions can evict a genuine match before BM25 sees it.
    dialect = session.get_bind().dialect.name
    predicates = [MemoryEntry.search_text.regexp_match(terms.pattern(word, dialect)) for word in q]
    lexical_filter = or_(*predicates)
    lexical_order = sum(predicate.cast(Integer) for predicate in predicates)
    focused = targets(query.query) if for_context else ()
    order = [lexical_order.desc(), MemoryEntry.id]
    if focused:
        # Many similarly named entities can share every token. Keep the
        # exact observed relationship eligible before truncating the pool.
        order.insert(0, and_(tuple_(MemoryEntry.subject, MemoryEntry.predicate).in_(focused),
                             MemoryEntry.kind == "research", MemoryEntry.category == "semantic").desc())
    rows = list(session.scalars(base.where(lexical_filter).order_by(*order).limit(cap)))
    lists = []
    if dialect == "postgresql":
        vector = func.to_tsvector(text("'simple'"), MemoryEntry.search_text)
        tsquery = func.websearch_to_tsquery(text("'simple'"), query.query)
        fts = list(session.scalars(base.where(vector.op("@@")(tsquery)).order_by(func.ts_rank_cd(vector, tsquery).desc(), MemoryEntry.id).limit(cap)))
        lists.append(fts)
        rows += fts
    rows = list({row.id: row for row in rows}.values())
    lexical = terms.scores(query.query, rows)
    lists.append([r for s, r in sorted(zip(lexical, rows), key=lambda p: (-p[0], p[1].id)) if s > 0])
    vector_used = False
    semantic_ids = set()
    if embedding is not None and cfg.memory_vector_enabled and model:
        encoded = vector_values(embedding, cfg.memory_embedding_dimensions)
        try:
            with session.begin_nested():
                if pgvector_available(session):
                    distance = text(f"CAST(memory_embeddings.vector_text AS vector({cfg.memory_embedding_dimensions})) <=> CAST(:memory_vector AS vector({cfg.memory_embedding_dimensions}))")
                    vrows = list(session.scalars(base.join(MemoryEmbedding, MemoryEmbedding.memory_id == MemoryEntry.id).where(
                        MemoryEmbedding.model == model, MemoryEmbedding.dimensions == cfg.memory_embedding_dimensions,
                        MemoryEmbedding.revision == MemoryEntry.revision,
                        text(f"(CAST(memory_embeddings.vector_text AS vector({cfg.memory_embedding_dimensions})) <=> CAST(:memory_vector AS vector({cfg.memory_embedding_dimensions}))) <= :max_distance"))
                        .order_by(distance, MemoryEntry.id).limit(cap).params(memory_vector=encoded, max_distance=1 - cfg.memory_semantic_threshold)))
                    lists.append(vrows)
                    rows += vrows
                    semantic_ids.update(row.id for row in vrows)
                    vector_used = True
        except SQLAlchemyError:
            log.warning("memory_vector_unavailable")
    # Exact entity lane and RRF; repeated IDs within a lane contribute once.
    entity_rows = subjects(query.query, rows)
    lists.append(entity_rows)
    # Walking the neighbors of an already resolved field adds unrelated
    # entities. Conflict checks still cover all peers in the eligible scope.
    resolved = focused and any((row.subject, row.predicate) in focused and row.kind == "research"
                               and row.category == "semantic" for row in entity_rows)
    if entity_rows and not resolved:
        found = graph(session, scope, entity_rows[0].subject, query.at, cfg.memory_graph_depth, query.known_at)
        ids = [r["id"] for r in found["facts"]]
        expanded = list(session.scalars(base.where(MemoryEntry.id.in_(ids)).limit(cfg.memory_graph_budget)))
        lists.append(expanded)
        rows += expanded
    fused = {}
    by_id = {r.id: r for r in rows}
    for lane in lists:
        seen = set()
        for rank, row in enumerate(lane, 1):
            if row.id not in seen:
                fused[row.id] = fused.get(row.id, 0) + 1 / (60 + rank)
                seen.add(row.id)
    weights = cfg.memory_weights
    ranked = []
    for identifier, fusion in fused.items():
        row = by_id[identifier]
        if query.known_at is not None:
            # Version snapshot is selected as of transaction time; never leak future corrections.
            snapshot = session.scalar(select(MemoryVersion).where(MemoryVersion.memory_id == identifier,
                MemoryVersion.recorded_at <= query.known_at).order_by(MemoryVersion.revision.desc()).limit(1))
            if not snapshot:
                continue
            data = {**snapshot.snapshot, "usefulness": 0}
        else:
            data = public(row)
        domain = row.properties.get("freshness", row.predicate if row.predicate in cfg.memory_freshness_days else "default")
        days = cfg.memory_freshness_days.get(domain, 365)
        days = max(.01, days) if math.isfinite(days) else 365
        reference_time = query.at if query.at is not None else now
        fresh = math.exp(-max(0, reference_time - data["valid_from"]) / (86400 * days))
        # Reciprocal ranks alone barely distinguish a keyword collision from
        # a full match. Preserve semantic-only hits without demanding overlap.
        lane_score = fusion * 61 / max(1, len(lists))
        coverage = terms.coverage(row.search_text)
        relevance = max(lane_score, .35 * lane_score + .65 * coverage)
        if identifier in semantic_ids:
            relevance = max(relevance, fusion * 61 / max(1, sum(bool(lane) for lane in lists)))
        components = {"fusion": relevance, "importance": row.importance,
                      "confidence": min(row.reliability, row.confidence), "freshness": fresh, "reliability": row.reliability}
        score = sum(max(0, min(1, weights.get(k, 0))) * v for k, v in components.items())
        # An explicit user rating affects prioritization, never fact status.
        # Do not project today's feedback into historical queries.
        rating = row.usefulness if query.known_at is None else 0
        score *= 1 + .15 * rating
        components.update(coverage=coverage, usefulness=rating)
        if data["state"] == "disputed":
            score *= .5
        ranked.append({**data, "score": round(score, 5), "explanation": components,
                       "warning": WARNING})
    if for_context:
        ranked = [r for r in ranked if r["state"] != "disputed" and relevant(r, query.query, focused)]
        # A single request can name multiple valid relations depending on
        # where the subject begins. Ranking is not evidence for either one.
        bindings = {(r["subject"], r["predicate"]) for r in ranked if r["kind"] == "research" and r["subject"]}
        if len(bindings) > 1:
            ranked = [r for r in ranked if r["kind"] != "research" or not r["subject"]]
    ranked.sort(key=lambda r: (-r["score"], r["id"]))
    selected, fingerprints = [], set()
    for row in ranked:
        key = context_identity(row) if for_context else (*context_identity(row), row["valid_from"])
        if key not in fingerprints:
            fingerprints.add(key)
            selected.append(row)
        if len(selected) >= min(query.limit, cap):
            break
    if for_context:
        allowed = {r.id for r in uncontested(session, [by_id[r["id"]] for r in selected], now)}
        selected = [row for row in selected if row["id"] in allowed]
    for row in sorted(selected, key=lambda item: item["id"]):
        session.execute(update(MemoryEntry).where(MemoryEntry.id == row["id"], MemoryEntry.owner == scope.owner).values(
            retrieval_count=MemoryEntry.retrieval_count + 1, last_accessed_at=now))
    return {"items": selected, "metrics": {"retrieval_ms": round((time.perf_counter() - started) * 1000, 3),
            "candidates": len(by_id), "vector_used": vector_used, "cache_hit": False, "reformulated": bool(terms.aliases)}}


def context(session, scope, objective, budget=None, *, embedding=None, model=None, observed_choices=None):
    cfg = settings()
    if (not cfg.memory_enabled or not cfg.memory_context_tokens
            or (budget is not None and budget <= 0) or len(tokens(objective[:2000])) < 3):
        return {"items": [], "tokens_upper_bound": 0}
    objective = objective[:2000]
    result = retrieve(session, scope, Search(query=objective, namespace=scope.namespace, task_id=scope.task_id, limit=8), embedding=embedding, model=model, for_context=True)
    if scope.namespace != "workspace":
        shared = retrieve(session, Scope(scope.owner, "workspace", scope.task_id, scope.agent_id),
            Search(query=objective, task_id=scope.task_id, limit=8), embedding=embedding, model=model, for_context=True)
        result["items"] = sorted([*result["items"], *shared["items"]], key=lambda row: (-row["score"], row["id"]))
        result["metrics"]["retrieval_ms"] = result["metrics"].get("retrieval_ms", 0) + shared["metrics"].get("retrieval_ms", 0)
    # UTF-8 bytes conservatively bound tokenizer usage; final native model request
    # still enforces its own schema/prompt/context ceiling.
    limit = min(cfg.memory_context_tokens, cfg.memory_context_tokens if budget is None else max(0, budget))
    rows = result["items"]
    items = pack(rows, limit, query=objective)
    if (observed_choices and len(items) == 1 and items[0]["id"] == rows[0]["id"]
            and items[0].get("subject")):
        from .route_context import prioritize

        ordered = prioritize(session, scope, objective, rows, observed_choices)
        if ordered is not rows:
            items = pack(ordered, limit, query=objective)
    return {"items": items, "tokens_upper_bound": len(json.dumps(items, ensure_ascii=False).encode()) if items else 0,
            **result["metrics"]}


def graph(session, scope, entity, at=None, depth=1, known_at=None):
    guard(session, scope)
    cfg = settings()
    frontier, visited, facts = {normalize(entity)}, set(), {}
    query = Search(query=entity, at=at, known_at=known_at)
    for _ in range(min(depth, cfg.memory_graph_depth)):
        current = frontier - visited
        if not current or len(facts) >= cfg.memory_graph_budget:
            break
        visited |= current
        rows = session.scalars(select(MemoryEntry).where(eligible(scope, query, time.time()),
            or_(MemoryEntry.subject.in_(current), func.lower(MemoryEntry.object).in_(current)))
            .order_by(MemoryEntry.id).limit(cfg.memory_graph_budget - len(facts)))
        frontier = set()
        for row in rows:
            data = public(row)
            if known_at is not None:
                snapshot = session.scalar(select(MemoryVersion).where(MemoryVersion.memory_id == row.id,
                    MemoryVersion.recorded_at <= known_at).order_by(MemoryVersion.revision.desc()).limit(1))
                if not snapshot:
                    continue
                data = {**snapshot.snapshot, "usefulness": 0}
            facts[row.id] = data
            frontier.update((normalize(data["subject"]), normalize(data["object"])))
    return {"facts": list(facts.values()), "visited": len(visited), "budget": cfg.memory_graph_budget}


def forget(session, scope, identifiers, *, suppress=True):
    policy(session, scope.owner, lock=True)
    guard(session, scope)
    # Resolve every requested ID before deleting anything, preserving atomic bulk semantics.
    rows = [entry_for(session, scope, identifier) for identifier in set(identifiers)]
    pending, removed = {r.id for r in rows}, set()
    while pending:
        batch = list(pending)[:settings().memory_batch_size]
        pending.difference_update(batch)
        removed.update(batch)
        # Lineage only, not contradiction edges. Authorization remains owner-bound.
        children = session.scalars(select(MemoryEntry.id).join(MemoryLink, MemoryLink.source_id == MemoryEntry.id).where(
            MemoryEntry.owner == scope.owner, MemoryLink.target_id.in_(batch), MemoryLink.relation == "derived_from"))
        pending.update(set(children) - removed)
    for row in session.scalars(select(MemoryEntry).where(MemoryEntry.owner == scope.owner, MemoryEntry.id.in_(removed))):
        fingerprints = [row.dedupe_key]
        if suppress:
            fingerprints.append(suppression_key(scope.owner, row.namespace, row.content))
        if row.source_job_id:
            fingerprints.append(source_key(scope.owner, row.source_job_id))
        for fingerprint in fingerprints:
            if not session.get(MemoryTombstone, (scope.owner, fingerprint)):
                session.add(MemoryTombstone(owner=scope.owner, dedupe_key=fingerprint, memory_id=row.id))
    session.flush()
    for identifier in sorted(removed):
        session.execute(delete(MemoryEntry).where(MemoryEntry.owner == scope.owner, MemoryEntry.id == identifier))
    return len(removed)


def maintenance_window(session, query, turn):
    """Rotate a bounded ordered batch. Count only when the first batch overflows."""
    limit = settings().memory_batch_size
    first = session.execute(query.limit(limit + 1)).all()
    if not first:
        return [], turn
    if len(first) <= limit:
        # Even one batch may hit its time budget before its final scope.
        start = turn % len(first)
        return first[start:] + first[:start], turn
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    if not total:
        return [], turn
    cycle, offset = divmod(turn, total)
    batch = session.execute(query.offset(offset).limit(limit)).all()
    return batch + first[:limit - len(batch)], cycle


def consolidate(session, scope, *, turn=0):
    """Lossless exact-content consolidation; no unsupported generated facts."""
    policy(session, scope.owner, lock=True)
    guard(session, scope)
    # Keep identical findings adjacent even when their UUIDs are far apart.
    now = time.time()
    query = select(MemoryEntry).where(visible(scope), MemoryEntry.state == "active",
        MemoryEntry.expires_at > now, MemoryEntry.valid_from <= now,
        or_(MemoryEntry.valid_until.is_(None), MemoryEntry.valid_until > now)).order_by(
            MemoryEntry.content, MemoryEntry.kind, MemoryEntry.source_job_id, MemoryEntry.id)
    batch, _ = maintenance_window(session, query, turn)
    rows = [row for (row,) in batch]
    groups = {}
    for row in rows:
        if row.usefulness:
            continue  # retain explicit rating on its original revision
        # Exact numeric/case content and identical contexts; preserve all evidence.
        # A task reference and its evidence IDs are meaningful only within
        # that job. Keep deletion and retention tied to the same source.
        key = (row.content, row.kind, row.category, row.access, row.agent_id, row.task_id,
               row.source_job_id, row.conversation_id,
               row.subject, row.predicate, row.object, row.valid_until, json.dumps(row.properties, sort_keys=True))
        groups.setdefault(key, []).append(row)
    merged = 0
    for group in groups.values():
        if len(group) < 2:
            continue
        first = group[0]
        refs = list({json.dumps(p, sort_keys=True): p for r in group for p in r.provenance}.values())
        if len(refs) > 20:
            continue
        schema = (NativeEpisode if first.category == "episodic" and first.kind == "observation"
                  and first.source_job_id else Candidate)
        candidate = schema(category=first.category, kind=first.kind, content=first.content,
            namespace=scope.namespace, access=first.access, agent_id=first.agent_id, task_id=first.task_id,
            source_job_id=first.source_job_id, conversation_id=first.conversation_id,
            subject=first.subject, predicate=first.predicate, object=first.object, properties=first.properties,
            valid_from=max(r.valid_from for r in group), valid_until=first.valid_until, provenance=refs,
            confidence=min(r.confidence for r in group), importance=max(r.importance for r in group))
        source_expiry = min(r.expires_at for r in group)
        new = ingest(session, scope.owner, candidate, trusted=True, expiry_limit=source_expiry)
        if not new or new.id in {r.id for r in group}:
            continue
        new.expires_at = min(new.expires_at, source_expiry)
        new.revision += 1
        version(session, new, "Consolidated evidence with minimum source expiry")
        for old in group:
            old.state = "archived"
            old.revision += 1
            version(session, old, "Lossless evidence consolidation")
            session.add(MemoryLink(source_id=new.id, target_id=old.id, relation="derived_from"))
        merged += 1
    enforce_quota(session, scope.owner)
    return {"groups_merged": merged, "scanned": len(rows)}


def maintenance(session):
    deadline = time.monotonic() + settings().memory_maintenance_timeout
    expired = list(session.execute(select(MemoryEntry.owner, MemoryEntry.namespace, MemoryEntry.id,
        MemoryEntry.task_id, MemoryEntry.agent_id).where(MemoryEntry.expires_at <= time.time())
        .order_by(MemoryEntry.owner, MemoryEntry.id).limit(settings().memory_batch_size)))
    count = 0
    for owner, namespace, identifier, task_id, agent_id in expired:
        if time.monotonic() >= deadline:
            break
        # Website/task FK cascades can have removed a memory concurrently.
        if session.get(MemoryEntry, identifier):
            count += forget(session, Scope(owner, namespace, task_id, agent_id), [identifier], suppress=False)
    session.execute(delete(MemoryEmbedding).where(MemoryEmbedding.memory_id.in_(
        select(MemoryEntry.id).where(MemoryEntry.expires_at <= time.time()))))
    return {"expired_removed": count}


def best_effort(function, *args, **kwargs):
    """Do not fail an authorized task when optional memory is unavailable."""
    try:
        if args and hasattr(args[0], "begin_nested"):
            with args[0].begin_nested():
                return function(*args, **kwargs)
        return function(*args, **kwargs)
    except (SQLAlchemyError, ValueError, HTTPException):
        log.warning("memory_operation_unavailable operation=%s", function.__name__)
        return None
