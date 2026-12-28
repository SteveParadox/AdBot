"""Bind optional historical context to the exact prompt at model admission."""
from dataclasses import dataclass
import hashlib
import json
import time

from sqlalchemy import select

from ...agent.model_accounting import HintsRevoked
from ...config import settings
from ...db import MemoryEntry
from .relevance import pack
from .service import Scope, agent_recall_allowed, best_effort, ordinary_context, policy, public, uncontested, visible


def references(items):
    # Recall returns at most eight site and eight shared hints. Legacy
    # AgentMemory has no revisions, so require an exact content match too.
    if (not isinstance(items, list) or not 0 < len(items) <= 16
            or any(not isinstance(item, dict) or not isinstance(item.get("id"), str)
                   or not 0 < len(item["id"]) <= 36
                   or ("revision" in item and type(item["revision"]) is not int) for item in items)):
        return ()
    return tuple((item["id"], item.get("revision")) for item in items)


def rebuild(session, scope, refs, *, query=""):
    """Reconstruct only selected revisions in rank order, without a new retrieval."""
    cfg = settings()
    if not refs or not cfg.memory_enabled or not cfg.memory_context_tokens:
        return []
    now = time.time()
    rows = {}
    scopes = [scope]
    if scope.namespace != "workspace":
        scopes.append(Scope(scope.owner, "workspace", scope.task_id))
    for source in scopes:
        current = {row.id: row for row in session.scalars(select(MemoryEntry).where(
            visible(source), ordinary_context(), MemoryEntry.id.in_([key for key, _ in refs]), MemoryEntry.expires_at > now,
            MemoryEntry.valid_from <= now, (MemoryEntry.valid_until.is_(None) | (MemoryEntry.valid_until > now)),
            MemoryEntry.state == "active"))}
        # Check graph conflicts within one namespace at a time.
        eligible = {key: current[key] for key, revision in refs if key in current and current[key].revision == revision}
        rows.update((row.id, row) for row in uncontested(session, eligible.values(), now))
    ranked = (public(rows[key]) for key in dict.fromkeys(key for key, _ in refs) if key in rows)
    return pack(ranked, cfg.memory_context_tokens, query=query[:2000])


def fingerprint(items):
    # A digest covers all fields and distinguishes JSON booleans from numbers.
    return hashlib.sha256(json.dumps(items, sort_keys=True, separators=(",", ":")).encode()).digest()


@dataclass(frozen=True, slots=True, repr=False)
class HintBinding:
    """Ephemeral admission metadata. Never store prompt text in the usage ledger."""
    refs: tuple
    digest: bytes

    @classmethod
    def capture(cls, items):
        return cls(references(items), fingerprint(items))

    def _current(self, session, scope, objective, lease_token):
        if not self.refs or not policy(session, scope.owner, lock=True).enabled:
            return False
        if scope.task_id:
            if not lease_token or not agent_recall_allowed(session, scope, lease_token):
                return False
            if not settings().memory_enabled:
                from ...agent.memory import relevant_memories
                if any(revision is not None for _, revision in self.refs):
                    return False
                items = relevant_memories(session, scope.owner, scope.namespace, objective,
                                          recheck_ids=[key for key, _ in self.refs])
                return self.digest == fingerprint(items)
        items = rebuild(session, scope, self.refs, query=objective)
        return bool(items) and self.digest == fingerprint(items)

    def require(self, session, scope, *, objective="", lease_token=None):
        if not best_effort(self._current, session, scope, objective, lease_token):
            raise HintsRevoked
