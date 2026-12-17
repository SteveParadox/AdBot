"""Deterministic publication checks for model-selected structured observations."""

import json
import re

from .routing import exhaustive_request, inventory_subject, words


def check_scope(objective, restricted, *, category=False, headers=()):
    """A model may propose a projection, but may not silently weaken the request."""
    if inventory_subject(objective) == "table rows" and restricted:
        raise ValueError("The requested rows cannot be filtered by a classification proposal")
    if category or restricted or not exhaustive_request(objective):
        return
    # A compound request can miss simple category routing. For an unfiltered
    # projection the requested columns must be present in the observed headers,
    # not just in output field names invented by the proposing model.
    match = re.search(r"\bwith\s+(.+?)[.!?]*$", objective, flags=re.I)
    if match:
        required = {w.removesuffix("s") for w in words(match[1]) if w not in {"a", "an", "the", "and", "their"}}
        observed = {w.removesuffix("s") for h in headers for w in words(h)}
        if not required or not required <= observed:
            raise ValueError("The requested condition cannot be verified from the observed columns")


def _proof_line(identity, row):
    # Keep the original strings. An identity need not be an output field.
    return " | ".join(dict.fromkeys((row.get("identity", identity), *row["fields"].values(),
                                     *row.get("observed_excerpts", ()), *row.get("observed_tags", ()))))


def capture_proof(group, state, url, step_id, evidence, max_bytes):
    """Bind each new record to its own observation. Never truncate a citation."""
    lines = [group["label"], *group["context"]]
    lines.extend(_proof_line(key, row) for key, row in state["records"].items() if row["step_id"] == step_id)
    proof = {"id": f"capture-{step_id}", "url": url, "step_id": step_id, "quote": "\n".join(lines)}
    proofs = [item for item in evidence if item["id"].startswith("capture-")]
    if any(item["id"] == proof["id"] for item in proofs):
        raise ValueError("This capture step has already been recorded")
    if len(json.dumps([state, *proofs, proof], ensure_ascii=False).encode()) > max_bytes:
        raise ValueError("The collection and its complete supporting excerpts exceed the capture budget")
    return proof


def cited_records(records, evidence, cited):
    """Check all contributing pages, including exclusions on exhaustive runs."""
    if not records:
        return False
    for identity, row in records.items():
        key = f"capture-{row['step_id']}"
        proof = evidence.get(key)
        if (not proof or key not in cited or proof.get("step_id") != row["step_id"]
                or proof.get("url") != row["source_url"] or _proof_line(identity, row) not in proof.get("quote", "")):
            return False
    return True
