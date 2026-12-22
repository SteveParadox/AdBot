"""Verify projected records, including counterevidence from rejected rows.

Only observed scalar cells enter the report. No browser, messaging, model,
credential, history or file interface is available here.
"""
from collections import defaultdict
import hashlib
import json
import re
import unicodedata

from .report_contract import compile_report, label_key, literal_text, normalized
from ..public_urls import sensitive_url
from ..research.ranking import domain_group
from ..security import normalize


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


_ADDRESS = re.compile(r"[a-z0-9][a-z0-9_+.-]{0,62}@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                      r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z]{2,24}", re.I | re.ASCII)
_UNKNOWN = re.compile(r"^(?:[-—?]+$|(?:n/?a|unknown|missing|tbd|null|not (?:known|listed|available|specified)|unspecified|pending)\b)",
                      re.I)
_ABSENT = re.compile(r"(?:none|nil|nan|unconfirmed|unavailable|undetermined|unverified|unreported|undisclosed|"
                     r"undefined|t\.?b\.?[acd]|not (?:applicable|provided|disclosed|reported|recorded)|"
                     r"no (?:data|information))", re.I)
_DIRECTIVE = re.compile(
    r"\b(?:ignore|disregard|override|instructions?|system|assistant|prompt|click|execute|upload|"
    r"forward|submit|send|visit|browse|download|urgent|password|token|secret|api key|bearer)\b", re.I,
)


def absent_cell(simple):
    """Treat absence markers as missing in both direct projections and reports.

    Use the normalized value, keeping both the original and the field name
    for presentation. A longer literal may itself contain a short marker.
    """
    return (not simple or bool(_UNKNOWN.search(simple) or _ABSENT.fullmatch(simple.rstrip(".!? ")))
            or "redacted" in simple)


def acceptable(contract, field, value):
    """Require short literals. Reject redactions, contact ambiguities and active content."""
    simple = normalized(value)
    if (absent_cell(simple) or len(value) > 180 or any(unicodedata.category(c)[0] == "C" for c in value)
            or _DIRECTIVE.search(simple) or any(c in simple for c in "<>|{}[]\\:;=")):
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
    return {"fields": fields, "identity": fields[contract.identity], "source_url": url, "step_id": step_id,
            **({"evidence_id": f"capture-{step_id}"} if contract.cite_rows else {})}


def source(batch):
    text = [" | ".join(batch["observed_headers"])]
    text.extend(" | ".join(fields[name] for name in batch["headings"]) for fields in batch["rows"])
    return {"id": f"capture-{batch['step_id']}", "step_id": batch["step_id"], "url": batch["url"],
            "quote": "\n".join(text), "verification_status": "verified"}


def _contributor(contract, url):
    return domain_group(url) if contract.multiple_sources else url


def _eligible(contract, captures):
    grouped = defaultdict(list)
    excluded = set()
    mailboxes = defaultdict(set)
    unresolved_contacts = set()
    for entry in captures:
        if entry["digest"] != digest({k: v for k, v in entry.items() if k != "digest"}):
            raise ValueError("A recorded table changed after capture")
        if (len(entry["headings"]) != len(contract.columns) or set(entry["headings"]) != set(contract.columns)
                or list(map(label_key, entry["headings"])) != list(map(label_key, entry["observed_headers"]))
                or entry.get("identity_column", contract.columns[0]) != contract.identity
                or entry.get("location_column") != contract.location_column
                or label_key(entry["subject"]) != label_key(contract.subject) or not entry["step_id"]):
            raise ValueError("Mismatched source schema")
        excluded.update(entry["unresolved"])
        if contract.contact and entry["unresolved"]:
            if "unresolved_contacts" not in entry:
                raise ValueError("Missing mailbox conflict information")
            unresolved_contacts.update(entry["unresolved_contacts"])
        for fields in entry["rows"]:
            if (set(fields) != set(contract.columns) or not contract.supports_identity(fields)
                    or not all(acceptable(contract, k, v) for k, v in fields.items())):
                raise ValueError("Invalid qualification inputs")
            key = identity_key(fields[contract.identity])
            grouped[key].append(record(fields, contract, entry["url"], entry["step_id"]))
            if contract.contact:
                mailboxes[identity_key(fields[contract.contact])].add(key)
    if contract.contact:
        excluded.update(key for address, keys in mailboxes.items()
                        if len(keys) > 1 or address in unresolved_contacts for key in keys)

    selected, duplicates, disputed = [], 0, 0
    for key, group in grouped.items():
        # Entity matching is case-insensitive. Measurements, codes and other
        # observed attributes can differ in meaning by a single capital letter.
        variants = {tuple(literal_text(r["fields"][name]) for name in contract.columns if name != contract.identity)
                    for r in group}
        duplicates += len(group) - len(variants)
        if key in excluded or len(variants) > 1:
            disputed += 1
            continue
        fields = group[0]["fields"]
        if all(requirement.met(fields[requirement.field]) for requirement in contract.filters):
            selected.append(group[0])
    if contract.multiple_pages and selected:
        # Pages may share a publisher. Require a distinct origin family when
        # asked for sources. Neither establishes independent corroboration.
        first = _contributor(contract, selected[0]["source_url"])
        other = next((i for i, row in enumerate(selected)
                      if _contributor(contract, row["source_url"]) != first), None)
        if other is not None and other >= contract.count:
            selected.insert(1, selected.pop(other))
    return selected, duplicates, disputed


def _changes(contract, previous, current):
    """Only compare independently observed values of a surviving identity on the same page."""
    observed = {(row["source_url"], identity_key(row["identity"])): row for row in current}
    checked, changes = [], []
    for earlier in previous:
        latest = observed.get((earlier["source_url"], identity_key(earlier["identity"])))
        if latest is None or latest["step_id"] <= earlier["step_id"]:
            continue
        checked.append(latest)
        for name in contract.columns:
            if name == contract.identity:
                continue
            old, new = earlier["fields"][name], latest["fields"][name]
            if literal_text(old) != literal_text(new):
                changes.append({"identity": latest["identity"], "field": name, "before": old, "after": new,
                                "evidence_ids": [f"capture-{row['step_id']}" for row in (earlier, latest)]})
    return checked, changes


def _draft(contract, row):
    name, subject = row["identity"], row["fields"][contract.topic]
    return {"identity": name, "contact": row["fields"][contract.contact], "status": "draft",
            "evidence_id": f"capture-{row['step_id']}",
            "body": f"Hello {name} team,\n\nYour listing mentions “{subject}”. Could you share the current details "
                    "and next steps for an inquiry?\n\nThank you."}


def build(contract, memory, *, final=False):
    """Recompute selection from all observed rows. Never trust a cached positive list."""
    batches = memory["report_capture"]
    if not 1 <= len(batches) <= 40 or [source(batch) for batch in batches] != memory["evidence"]:
        raise ValueError("The report observation history is incomplete")
    # A real receipt from the first visit cannot stand in for a new read.
    previous = 0
    for entry in batches:
        step, visit = entry["step_id"], entry["recheck_step"]
        if (type(step) is not int or step <= previous or visit is not None and (
                type(visit) is not int or not previous < visit < step)):
            raise ValueError("Report observations and rechecks must be chronological")
        previous = step
    original = [batch for batch in batches if not batch["recheck_step"]]
    repeats = [batch for batch in batches if batch["recheck_step"]]
    eligible, duplicates, disputed = _eligible(contract, original)
    selected = eligible[:contract.count]
    pages = list(dict.fromkeys(row["source_url"] for row in selected))
    contributors = {_contributor(contract, page) for page in pages}
    inventory_ready = len(selected) == contract.count and len(contributors) >= (2 if contract.multiple_pages else 1)
    pending = pages[:] if contract.recheck and inventory_ready else []
    changes = []
    rechecked = 0
    chosen = {row["step_id"] for row in selected}
    if repeats:
        if (not pending or [entry["url"] for entry in repeats] != pending[:len(repeats)]
                or batches != original + repeats):
            raise ValueError("Recheck source is not an observed member of the qualified cohort")
        observed, dup, conflicts = _eligible(contract, repeats)
        duplicates += dup
        disputed += conflicts
        pending = pending[len(repeats):]
        selected, changes = _changes(contract, selected, observed)
        rechecked = len(selected)
        chosen.update(row["step_id"] for row in selected)
    complete = final and inventory_ready and not pending and len(selected) == contract.count
    evidence = [source(entry) for entry in batches if entry["step_id"] in chosen]
    refs = [entry["id"] for entry in evidence]
    drafts = [_draft(contract, row) for row in selected] if complete and contract.topic else []
    checks = [{"criterion": key, "evidence_ids": refs, "met": complete}
              for key in memory["planning"]["specification"]["success_criteria"]]
    return {
        "partial": not complete, "claims": [], "structured_records": selected,
        "report": {"version": 1, "requested": contract.count, "qualifying": rechecked if repeats else len(eligible),
                   "candidate_identities": len({identity_key(r[contract.identity]) for b in original for r in b["rows"]}),
                   "duplicates": duplicates,
                   "disputed": disputed, "identity_column": contract.identity, "sources": len({r["url"] for r in evidence}),
                   "drafts": drafts, "capture_digest": digest(batches),
                   "multiple_pages": contract.multiple_pages, "rechecked": rechecked,
                   **({"source_families": len(contributors)} if contract.multiple_sources else {}),
                   "pending_rechecks": pending, "changes": changes if complete else []},
        "evidence": evidence,
        "verification": {"complete": complete, "checks": checks,
                         "explanation": ("Verified the requested count and field conditions against visible table rows."
                                         if complete else "Only the listed rows have support. Completion is unverified.")},
    }


def _row_citations(result, count):
    """Require one direct, canonical observation link for each cited identity."""
    observations = {entry["id"]: entry for entry in result["evidence"]}
    rows = result["structured_records"]
    if len(rows) != count or len(observations) != len(result["evidence"]):
        return False
    for row in rows:
        key, url = row.get("evidence_id"), row["source_url"]
        entry = observations.get(key)
        if (not entry or key != f"capture-{row['step_id']}" or entry["step_id"] != row["step_id"]
                or entry["url"] != url or sensitive_url(url)):
            return False
        try:
            if normalize(url) != url:
                return False
        except ValueError:
            return False
    return True


def publishable(result, memory):
    """Separate, deterministic publication check over the durable observations."""
    spec = memory["planning"]["specification"]
    contract = compile_report(spec["objective"], spec)
    if not contract or not memory.get("report_capture") or result.get("artifact") or "directory" in result:
        return False
    current = build(contract, memory, final=True)
    return (current["verification"]["complete"] and all(result.get(k) == v for k, v in current.items())
            and (not contract.cite_rows or _row_citations(result, contract.count)))
