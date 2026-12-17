"""Verify projected records, including counterevidence from rejected rows.

Only observed scalar cells enter the report. No browser, messaging, model,
credential, history or file interface is available here.
"""
from collections import defaultdict
import hashlib
import json
import re
import unicodedata

from .report_contract import compile_report, normalized


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


_ADDRESS = re.compile(r"[a-z0-9][a-z0-9_+.-]{0,62}@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                      r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z]{2,24}", re.I | re.ASCII)
_UNKNOWN = re.compile(r"^(?:[-—?]+$|(?:n/?a|unknown|missing|tbd|null|not (?:known|listed|available|specified)|unspecified|pending)\b)",
                      re.I)
_DIRECTIVE = re.compile(
    r"\b(?:ignore|disregard|override|instructions?|system|assistant|prompt|click|execute|upload|"
    r"forward|submit|send|visit|browse|download|urgent|password|token|secret|api key|bearer)\b", re.I,
)


def acceptable(contract, field, value):
    """Require short literals. Reject redactions, contact ambiguities and active content."""
    simple = normalized(value)
    if (not simple or len(value) > 180 or any(unicodedata.category(c)[0] == "C" for c in value)
            or _UNKNOWN.search(simple) or _DIRECTIVE.search(simple)
            or "redacted" in simple or any(c in simple for c in "<>|{}[]\\:;=")):
        return False
    if field == contract.contact:
        return bool(_ADDRESS.fullmatch(value) and ".." not in value and ".@" not in value)
    if "@" in simple or simple.startswith(("+", "www.")):
        return False
    if field in (contract.identity, contract.topic):
        # Draft text interpolates only these short noun phrases, never HTML
        # or the contents of an arbitrary free-form description.
        return bool(len(value) <= 90 and re.fullmatch(r"[\w][\w &,'’().-]*", value) and "  " not in value
                    and not re.search(r"\.[a-z]{2,}\b", simple))
    return True


def identity_key(value):
    return digest(normalized(value))


def record(fields, contract, url, step_id):
    return {"fields": fields, "identity": fields[contract.identity], "source_url": url, "step_id": step_id}


def source(batch):
    text = [" | ".join(batch["headings"])]
    text.extend(" | ".join(fields[name] for name in batch["headings"]) for fields in batch["rows"])
    return {"id": f"capture-{batch['step_id']}", "step_id": batch["step_id"], "url": batch["url"],
            "quote": "\n".join(text), "verification_status": "verified"}


def _eligible(contract, captures):
    grouped = defaultdict(list)
    excluded = set()
    mailboxes = defaultdict(set)
    for entry in captures:
        if entry["digest"] != digest({k: v for k, v in entry.items() if k != "digest"}):
            raise ValueError("A recorded table changed after capture")
        if (len(entry["headings"]) != len(contract.columns) or set(entry["headings"]) != set(contract.columns)
                or normalized(entry["subject"]) != normalized(contract.subject) or not entry["step_id"]):
            raise ValueError("Mismatched source schema")
        excluded.update(entry["unresolved"])
        for fields in entry["rows"]:
            if set(fields) != set(contract.columns) or not all(acceptable(contract, k, v) for k, v in fields.items()):
                raise ValueError("Invalid qualification inputs")
            key = identity_key(fields[contract.identity])
            grouped[key].append(record(fields, contract, entry["url"], entry["step_id"]))
            if contract.contact:
                mailboxes[normalized(fields[contract.contact])].add(key)
    if contract.contact:
        excluded.update(key for keys in mailboxes.values() if len(keys) > 1 for key in keys)

    selected, duplicates, disputed = [], 0, 0
    for key, group in grouped.items():
        variants = {tuple(normalized(r["fields"][name]) for name in contract.columns) for r in group}
        duplicates += len(group) - len(variants)
        if key in excluded or len(variants) > 1:
            disputed += 1
            continue
        fields = group[0]["fields"]
        if all(requirement.met(fields[requirement.field]) for requirement in contract.filters):
            selected.append(group[0])
    return selected, duplicates, disputed


def _draft(contract, row):
    name, subject = row["identity"], row["fields"][contract.topic]
    return {"identity": name, "contact": row["fields"][contract.contact], "status": "draft",
            "evidence_id": f"capture-{row['step_id']}",
            "body": f"Hello {name} team,\n\nYour listing mentions “{subject}”. Could you share the current details "
                    "and next steps for an inquiry?\n\nThank you."}


def build(contract, memory, *, final=False):
    """Recompute selection from all observed rows. Never trust a cached positive list."""
    batches = memory["report_capture"]
    eligible, duplicates, disputed = _eligible(contract, batches)
    selected = eligible[:contract.count]
    complete = final and len(selected) == contract.count
    chosen = {row["step_id"] for row in selected}
    evidence = [source(entry) for entry in batches if entry["step_id"] in chosen]
    refs = [entry["id"] for entry in evidence]
    if not all(entry in memory["evidence"] for entry in evidence):
        raise ValueError("The report lost a cited observation")
    drafts = [_draft(contract, row) for row in selected] if complete and contract.topic else []
    checks = [{"criterion": key, "evidence_ids": refs, "met": complete}
              for key in memory["planning"]["specification"]["success_criteria"]]
    return {
        "partial": not complete, "claims": [], "structured_records": selected,
        "report": {"version": 1, "requested": contract.count, "qualifying": len(eligible), "duplicates": duplicates,
                   "disputed": disputed, "identity_column": contract.identity, "sources": len({r["url"] for r in evidence}),
                   "drafts": drafts, "capture_digest": digest(batches)},
        "evidence": evidence,
        "verification": {"complete": complete, "checks": checks,
                         "explanation": ("Verified the requested count and field conditions against visible table rows."
                                         if complete else "Only the listed rows have support. Completion is unverified.")},
    }


def publishable(result, memory):
    """Separate, deterministic publication check over the durable observations."""
    spec = memory["planning"]["specification"]
    contract = compile_report(spec["objective"], spec)
    if not contract or not memory.get("report_capture") or result.get("artifact") or "directory" in result:
        return False
    current = build(contract, memory, final=True)
    # Verification status is assigned at the end of the normal action lifecycle.
    return current["verification"]["complete"] and all(result.get(k) == v for k, v in current.items())
