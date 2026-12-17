"""Reconcile repeated listings before verification and after checkpoint restore.

The source URL is provenance. It neither makes two copies distinct nor allows a
negative observation to be forgotten when a source is released. A conflicted
identity stays withheld for this task. Other independently verified rows remain
usable, including when enough alternatives satisfy the objective.
"""

import hashlib
import json

from .outcomes import backed_by_capture, normalized


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _fact(value, identity):
    # Normalize identity spellings consistently with the count verifier.
    # Do not case-fold other values, such as case-sensitive units or codes.
    return identity if normalized(value) == identity else " ".join(value.split())


def observed_facts(segments, identity):
    """Compare original header/value pairs even when the projection omits them."""
    return _digest(sorted((normalized(cell["label"]), _fact(cell["value"], identity)) for cell in segments))


def same_facts(left, right):
    def facts(row):
        identity = normalized(row["identity"])
        return (identity, row.get("observed_facts"),
                sorted((normalized(key), _fact(value, identity)) for key, value in row.get("fields", {}).items()),
                sorted(_fact(value, identity) for value in row.get("observed_excerpts", [])))

    return facts(left) == facts(right)


def witness(step_id, values):
    """Keep a bounded excerpt and the step reference, never an invented verdict."""
    return {"step_id": step_id, "excerpt": " | ".join(values)[:500], "digest": _digest(values)}


def _observation(row):
    return witness(row["step_id"], row.get("observed_excerpts", list(row["fields"].values())))


def withhold(blocked, key, reason, *observations):
    # First decisive conflict wins. Repeated pages cannot grow history forever
    # or clear a disqualifying observation just by repeating a positive claim.
    blocked.setdefault(key, {"reason": reason, "observations": list(observations)})


def merge_qualified_records(previous, current, blocked=()):
    """Return one complete, current copy per uncontested identity."""
    seen, rejected = {}, set(blocked)
    for row in [*previous, *current]:
        key = normalized(row.get("identity"))
        if not key or key in rejected:
            continue
        if row.get("classification") != "match" or key in seen and not same_facts(seen[key], row):
            rejected.add(key)
            seen.pop(key, None)
        else:
            # Never splice facts, fields or citations from different copies.
            seen[key] = row
    return {row["identity"]: row for row in seen.values()}


def has_current_match(memory, capture):
    blocked = memory["enumeration_review"]["withheld"]
    return any(row.get("classification") == "match" and normalized(row["identity"]) not in blocked
               for row in capture["records"].values())


def _sources(evidence):
    return [[row["id"], row["step_id"], row["url"], row["quote"]]
            for row in evidence if row["id"].startswith("capture-")]


def _seal(objective, memory):
    capture = memory.get("structured_capture", {})
    partial = memory.get("research_partial", {})
    # Resource reservations and later verification_status markings can change.
    # Bind the actual observed values, judgments, proofs and withheld identities.
    return _digest(["enumeration-v1", objective, memory["enumeration_review"]["withheld"],
                    {k: v for k, v in capture.items() if k != "classification_calls"},
                    partial.get("structured_records"), partial.get("verification"), partial.get("partial"),
                    _sources(partial.get("evidence", [])), _sources(memory["evidence"]),
                    memory.get("capture_receipts", {})])


def require_current(objective, memory):
    """Reject altered or incomplete history rather than trusting an old positive."""
    if "enumeration_review" not in memory:
        if not (memory.get("structured_capture") or memory.get("research_partial", {}).get("structured_records")
                or memory.get("rejected_collection_scopes")):
            return
    else:
        try:
            if memory["enumeration_review"]["digest"] == _seal(objective, memory):
                return
        except (KeyError, AttributeError, TypeError, ValueError):
            pass
    raise ValueError("The observed listing or its qualification history changed")


def refresh(objective, memory, cfg):
    """Checkpoint a worker-owned transition. Caller validates the previous state."""
    review = memory.setdefault("enumeration_review", {"withheld": {}})
    blocked = dict(review["withheld"])
    capture = memory.get("structured_capture", {})
    partial = memory.get("research_partial", {})
    prior = {normalized(row["identity"]): row for row in partial.get("structured_records", ())}
    blocked.update({k: v for k, v in capture.pop("withheld", {}).items() if k not in blocked})
    for row in capture.get("records", {}).values():
        key = normalized(row["identity"])
        if key in blocked:
            continue
        if key in prior and not same_facts(prior[key], row):
            withhold(blocked, key, "changed", _observation(prior[key]), _observation(row))
        elif row.get("classification") in {"excluded", "unknown"}:
            withhold(blocked, key, row["classification"], _observation(row))
    if blocked.keys() & prior.keys():
        retained = [row for key, row in prior.items() if key not in blocked]
        quantity = memory.get("quantity_review") or {}
        if quantity.get("outcome") == "verified_partial":
            count = min(quantity["verified_count"], len(retained))
            memory["quantity_review"] = {**quantity, "verified_count": count,
                                         "outcome": "verified_partial" if count else "insufficient_evidence"}
        if retained:
            ids = {f"capture-{row['step_id']}" for row in retained}
            partial["structured_records"] = retained
            partial["evidence"] = [proof for proof in partial["evidence"] if proof["id"] in ids]
        else:
            memory.pop("research_partial", None)
            partial = {}
    rows = [*capture.get("records", {}).values(), *partial.get("structured_records", ())]
    keys = blocked.keys() | {normalized(row["identity"]) for row in rows}
    if (len(keys) > cfg.agent_collection_max_rows
            or len(json.dumps([blocked, rows], ensure_ascii=False).encode()) > cfg.agent_collection_max_bytes):
        # Never evict negative observations to accommodate a larger inventory.
        review.pop("digest", None)
        memory.pop("research_partial", None)
        raise ValueError("The cumulative listing and its qualification history exceed the collection budget")
    review["withheld"] = blocked
    review["digest"] = _seal(objective, memory)


def grounded(memory, rows):
    """All returned rows must have an observed projection and a live source."""
    evidence = {row["id"]: row for row in memory["evidence"]}
    bindings = memory.get("capture_receipts", {})
    return all(row.get("classification") == "match" and row.get("classification_evidence")
               and backed_by_capture(row, evidence.get(f"capture-{row['step_id']}", {}), bindings)
               for row in rows)


def consistent(objective, memory, result):
    """Rebuild the eligible set under the worker lock, including on cancellation."""
    try:
        if ("enumeration_review" not in memory and "enumeration_classification_calls" not in memory
                and "observed_scopes" not in (memory.get("structured_capture") or {})
                and (memory.get("execution_route") or {}).get("name") != "enumeration"):
            return True
        require_current(objective, memory)
        blocked = memory["enumeration_review"]["withheld"]
        capture = memory.get("structured_capture", {})
        previous = memory.get("research_partial", {}).get("structured_records", [])
        if result.get("partial"):
            expected = merge_qualified_records(previous, [], blocked)
        else:
            expected = merge_qualified_records([] if capture.get("exhaustive") else previous,
                                               capture["records"].values(), blocked)
        offered = result["structured_records"]
        # Database JSON objects need not preserve Python insertion order.
        indexed = {row["identity"]: row for row in offered}
        if not offered or len(indexed) != len(offered) or indexed != expected or not grounded(memory, offered):
            return False
        live = {source[0]: source for source in _sources(memory["evidence"])}
        cited = {source[0]: source for source in _sources(result["evidence"])}
        return all(cited.get(key) == live[key] for key in (f"capture-{row['step_id']}" for row in offered))
    except (KeyError, AttributeError, TypeError, ValueError):
        return False
