"""Versioned, bounded research progress snapshots.

Job execution_state is authoritative under the worker lease. Counters are
loaded independently from ResearchTask.usage and are never restored here.
"""
import json
from collections import Counter
from copy import deepcopy

from ..config import settings
from .evidence import source_id, valid_reference
from .gaps import GapPlan, Subquestion
from .navigation import safe_link
from .policy import PublicPolicy
from .ranking import Independence
from .shared_cache import digest
from .shopping_review import bound_inventory

VERSION = 4
MAX_CHECKPOINT_BYTES = 8 * 1024 * 1024
# Largest allowed synthesis profile has three batches. Each Summary schema
# accepts at most fourteen proposals before mode-specific pruning.
MAX_SAVED_CLAIMS = 3 * 14
COUNTERS = ("provider_requests", "provider_failures", "provider_ms", "provider_rate_limits")


def policy_stamp(version=VERSION):
    cfg = settings()
    return digest([version, cfg.research_excluded_domains, cfg.user_agent_default,
                   cfg.research_browser_enabled])


def scope_stamp(engine):
    return digest([engine.owner, engine.conversation, engine.question.model_dump(mode="json"),
                   engine.mode.value, engine.country, engine.freshness])


def _synthesis_digest(engine, scope, state):
    """Detect accidental substitution of verifier inputs or output in storage.

    The job lease is the trust boundary. A matching digest never bypasses
    citation, conflict, freshness or objective checks when work resumes.
    """
    # Include the complete set of observations. A matching cited passage
    # cannot establish that contrary evidence survived the handoff too.
    payload = {k: v for k, v in state.items() if k not in {"scope", "version", "policy", "synthesis_digest"}}
    return digest([scope, engine.intent, engine.context, payload])


def capture(engine):
    state = {
        "version": VERSION, "policy": policy_stamp(), "scope": scope_stamp(engine),
        "next_round": engine.next_round, "search_done": engine.search_done,
        "pending_ranked": engine.pending_ranked, "round_page_limit": engine.round_page_limit,
        "round_page_start": engine.round_page_start, "round_link_attempts": engine.round_link_attempts,
        "queries": engine.queries, "hits": engine.hits,
        "sources": engine.sources, "evidence": engine.evidence, "products": engine.products,
        "attempted": sorted(engine.attempted), "content_hashes": sorted(engine.content_hashes),
        "independence": {"parents": engine.independence.parents, "domains": engine.independence.domains,
                         "fingerprints": {k: sorted(v) for k, v in engine.independence.fingerprints.items()}},
        "gap_plan": engine.gap_plan.snapshot() if engine.gap_plan else None,
        "coverage_rounds": engine.coverage_rounds, "claims": engine.claims,
        "notes": engine.notes, "quality": engine.result_quality, "model_failed": engine.model_failed,
        "synthesis_state": engine.synthesis_state, "synthesis_done": engine.synthesis_done,
        "metrics": engine.metrics,
    }
    state["synthesis_digest"] = _synthesis_digest(engine, state["scope"], state)
    return state


def freeze(engine):
    # Round-trip to detach mutable state before handing it to the IO thread.
    try:
        raw = json.dumps(capture(engine), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    except (ValueError, TypeError, OverflowError, RecursionError):
        return None
    if len(raw.encode("ascii")) > MAX_CHECKPOINT_BYTES:
        return None
    return json.loads(raw)


def restore(engine, state):
    """Restore only server-generated, matching-version/policy state.

    Reject invalid state before mutating the engine. A policy change discards
    cached progress, never the already-charged durable task usage.
    """
    # Legacy v2 states were stored under the same owner-fenced job lease.
    # All newly written states are also bound to the effective request.
    if not isinstance(state, dict) or state.get("version") not in (2, 3, VERSION):
        return False
    if state.get("policy") != policy_stamp(state["version"]):
        return False
    scope = scope_stamp(engine)
    if (state["version"] >= 3 or "scope" in state) and state.get("scope") != scope:
        return False
    try:
        progress = state["synthesis_state"] or {}
        accepted = progress.get("accepted", [])
        if (state["quality"] not in ("complete", "partial")
                or not isinstance(state["claims"], list) or len(state["claims"]) > MAX_SAVED_CLAIMS
                or not isinstance(accepted, list) or len(accepted) > MAX_SAVED_CLAIMS
                or any(type(state[key]) is not bool for key in ("search_done", "synthesis_done", "model_failed"))):
            return False
        if ((state["version"] == VERSION or "synthesis_digest" in state)
                and state.get("synthesis_digest") != _synthesis_digest(engine, scope, state)):
            return False
        if not 0 <= state["next_round"] <= engine.budget.rounds:
            return False
        if len(state["sources"]) > engine.budget.pages or len(state["attempted"]) > engine.budget.pages * 3:
            return False
        if any(key != source["id"] or PublicPolicy().check(source["url"]) != source["url"]
               for key, source in state["sources"].items()):
            return False
        attempts = state.get("round_link_attempts", 0)
        if type(attempts) is not int or not 0 <= attempts <= 2:
            return False
        # Only observed forward table links enter the durable candidate
        # queue. Bind them to their actual parent page and child digest.
        pending_links = [row for row in state["pending_ranked"] or [] if row["provider"] == "observed_link"]
        if len(pending_links) > 2:
            return False
        for row in pending_links:
            meta = row["source_metadata"]
            parent, child = meta["parent_url"], row["url"]
            source = state["sources"][source_id(parent)]
            if (source["url"] != parent or row["canonical_url"] != child
                    or source["metadata"]["next_table_source"] != source_id(child)
                    or meta["table_continuation"] is not True or not safe_link(parent, child, meta["link_label"])):
                return False
        if len(state["evidence"]) > engine.budget.pages * 24:
            return False
        if any(key != row["id"] or not isinstance(row["quote"], str)
               or not valid_reference(key, state["evidence"], state["sources"])
               for key, row in state["evidence"].items()):
            return False
        if not bound_inventory(state["products"], state["evidence"], state["sources"],
                               engine.country, engine.budget.pages * 12):
            return False
        offered = set()
        for row in progress.get("presented", []):
            observed = state["evidence"][row["id"]]
            if (row["id"] in offered or row["quote"] != observed["quote"]
                    or row["kind"] != observed["kind"] or row.get("page") != observed.get("page")
                    or row.get("date") != observed.get("published_at")):
                return False
            offered.add(row["id"])
        if any(not set(claim["evidence"]) <= offered for claim in accepted):
            return False
        if any(i not in state["evidence"] for c in state["claims"] + accepted for i in c["evidence"]):
            return False
        independence = Independence()
        index = state["independence"]
        independence.parents = dict(index["parents"])
        independence.domains = dict(index["domains"])
        independence.fingerprints = {k: frozenset(v) for k, v in index["fingerprints"].items()}
        # Union-find parents always point to themselves or a smaller root.
        # Validate that invariant before calling root(), which compresses paths.
        if (not independence.domains.keys() <= state["sources"].keys()
                or not independence.fingerprints.keys() <= independence.domains.keys()
                or not independence.parents.keys() <= set(independence.domains.values())
                or any(len(v) > 1024 for v in independence.fingerprints.values())
                or any(parent not in independence.parents or parent > key
                       for key, parent in independence.parents.items())):
            return False
        plan = None
        if state["gap_plan"]:
            plan = GapPlan("")
            plan.questions = [Subquestion(**row) for row in state["gap_plan"]]
            if len(plan.questions) > 5 or any(i not in state["evidence"] for q in plan.questions for i in q.evidence):
                return False
        sources = {key: dict(row) for key, row in state["sources"].items()}
        metrics = dict(state["metrics"])
        metrics["shared_origin_sources"] = independence.rebuild(sources)
        for key in COUNTERS:
            metrics[key] = Counter(metrics.get(key, {}))
        # Keep the lease-fenced usage count, including operations dispatched
        # after the last checkpoint and ambiguous transport outcomes.
        metrics["model_calls"] = engine.metrics["model_calls"]
        restored = {
            "next_round": state["next_round"], "search_done": state["search_done"],
            "pending_ranked": state["pending_ranked"], "round_page_limit": state["round_page_limit"],
            "round_page_start": state["round_page_start"], "round_link_attempts": attempts,
            "queries": state["queries"], "hits": state["hits"],
            "sources": sources, "evidence": state["evidence"], "products": state["products"],
            "attempted": set(state["attempted"]), "content_hashes": set(state["content_hashes"]),
            "independence": independence, "gap_plan": plan, "coverage_rounds": state["coverage_rounds"],
            "claims": state["claims"], "notes": state["notes"], "result_quality": state["quality"],
            "model_failed": state["model_failed"], "synthesis_state": state["synthesis_state"],
            "synthesis_done": state["synthesis_done"],
        }
        # Reconciliation and rendering update claims, notes and offers.
        # Keep the captured batch available for another interruption.
        restored = deepcopy(restored)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
        return False
    for key, value in restored.items():
        setattr(engine, key, value)
    engine.metrics.update(metrics)
    return True
