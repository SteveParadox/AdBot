"""Independent adjudication of worker-owned observations and verification records.

No tool, model, or authorization client is available here. Callers construct
inputs from trusted state. A proposal cannot supply its own verified flags.
"""

from collections import defaultdict
import hashlib
import json
import math
import re
from unicodedata import normalize


def normalized(value):
    if not isinstance(value, str):
        return ""
    return " ".join(normalize("NFKC", value).casefold().split())


def _identifiers(values):
    if not isinstance(values, list) or any(not normalized(value) for value in values):
        raise ValueError("Invalid identifier list")
    return set(values)


def _present(value):
    if isinstance(value, str):
        return bool(value.strip())
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _verified_rows(records, evidence, required_fields):
    """A duplicate contributes at most one unit. A conflict poisons that identity."""
    observations = {}
    for row in evidence:
        identifier = row.get("id")
        if not normalized(identifier) or identifier in observations:
            raise ValueError("Missing or duplicate observation ID")
        observations[identifier] = (
            row.get("verified") is True and bool(normalized(row.get("source"))) and bool(normalized(row.get("quote")))
        )
    grouped = defaultdict(list)
    for record in records:
        identifier = normalized(record.get("id"))
        if not identifier:
            raise ValueError("Missing record identity")
        grouped[identifier].append(record)
    verified = set()
    disputed = set()
    for identifier, copies in grouped.items():
        values = {}
        for record in copies:
            if record.get("conflicts"):
                disputed.add(identifier)
            fields = record.get("fields", {})
            for field, value in fields.items():
                if not _present(value):
                    continue
                text = normalized(str(value))
                if field in values and values[field] != text:
                    disputed.add(identifier)
                values[field] = text
            refs = _identifiers(record["evidence_ids"])
            if (refs and all(observations.get(key) for key in refs)
                    and record.get("eligible") is True and all(_present(fields.get(key)) for key in required_fields)):
                verified.add(identifier)
        if identifier in verified and any(r.get("eligible") is False for r in copies):
            disputed.add(identifier)
    return verified - disputed, len(records) - len(grouped), disputed


def assess(params):
    """Apply the same completion lattice at proposal review and worker publication."""
    external = params.get("external") or {}
    count = params.get("required_count", 1)
    missing = []
    verified = set()
    duplicates = 0
    try:
        if type(count) is not int or count < 1 or not isinstance(external, dict):
            raise ValueError("Invalid completion requirements")
        verified, duplicates, disputed = _verified_rows(
            params.get("records", []), params.get("evidence", []), _identifiers(params.get("required_fields", [])),
        )
        required_ids = {normalized(k) for k in _identifiers(params.get("required_ids", []))}
        if len(verified) < count:
            missing.append("record_count")
        if not required_ids <= verified:
            missing.append("required_records")
        for need, met in (("constraints", "verified_constraints"), ("required_artifacts", "verified_artifacts")):
            if not _identifiers(params.get(need, [])) <= _identifiers(params.get(met, [])):
                missing.append(need)
        if params.get("pending_dependencies"):
            missing.append("dependencies")
        if params.get("contradictions") or disputed:
            missing.append("conflicts")
        effect = external.get("status", "pending")
        requested = external.get("requested") is True
        if effect in {"unknown", "in_flight"} or (effect == "verified" and not normalized(external.get("receipt_id"))):
            outcome = "external_outcome_unknown"
            missing.append("receipt")
        elif requested and external.get("authorized") is not True:
            outcome = "blocked_by_authorization"
            missing.append("authorization")
        elif params.get("failed") or effect == "failed":
            outcome = "failed"
            missing.append("execution")
        elif "conflicts" in missing:
            outcome = "unresolved"
        else:
            if requested and effect != "verified":
                missing.append("external_confirmation")
            if not missing:
                outcome = "verified_complete"
            elif verified:
                outcome = "verified_partial"
            elif requested and effect == "pending":
                outcome = "unresolved"
            else:
                outcome = "insufficient_evidence"
    except (TypeError, ValueError, KeyError, AttributeError):
        outcome, missing = "unresolved", ["inconsistent_evidence"]
        if isinstance(external, dict) and external.get("status") in ("unknown", "in_flight"):
            outcome = "external_outcome_unknown"
    return {"outcome": outcome, "verified_count": len(verified), "duplicate_count": duplicates,
            "required_count": count if type(count) is int else None, "missing": missing}


_SMALL = {word: i for i, word in enumerate((
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty"
).split())}
_SMALL.update(thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90)
_NUMBER = r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,8}|" + "|".join(_SMALL) + ")"
_COUNT = re.compile(
    r"\b(?:list|collect|identify|extract|return|show|gather|find|provide|give|locate|compile|include|verify)"
    r"\s+(?:me\s+)?(?:a\s+list\s+of\s+)?(?:(?:the|all|first|top|best|next)\s+)?"
    rf"(?:(at least|no fewer than|exactly|up to|at most|no more than)\s+)?({_NUMBER})"
    rf"(?:[ -](hundred|thousand|{_NUMBER}))?\s+([\w'-]+)", re.I,
)
# A time or unit in leading position does not define the cardinality of an inventory.
_DIMENSION = re.compile(r"(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|%|percent|am|pm|km|kg|miles?)$", re.I)


def quantity_request(objective, criteria=()):
    """Conservative literal bounds. No number from a proposal or web page is used."""
    lower, upper = 0, None
    for instruction in (objective, *criteria):
        for match in _COUNT.finditer(instruction.casefold()):
            comparison, first, second, noun = match.groups()
            if _DIMENSION.fullmatch(noun) or noun in {"is", "was", "or", "and", "of", "from", "to"}:
                continue
            count = _SMALL[first] if first in _SMALL else int(first.replace(",", ""))
            if second in {"hundred", "thousand"}:
                count *= 100 if second == "hundred" else 1000
            elif second:
                if count < 20 or count % 10 or not 1 <= _SMALL.get(second, 0) <= 9:
                    continue
                count += _SMALL[second]
            if not count or (1900 <= count <= 2199 and not comparison):
                continue
            if comparison in {"up to", "at most", "no more than", "exactly"}:
                upper = min(count, upper) if upper is not None else count
            if comparison not in {"up to", "at most", "no more than"}:
                lower = max(lower, count)
    return {"minimum": max(lower, 1), "maximum": upper} if lower or upper is not None else None


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _row_binding(row):
    return _digest([row.get(key) for key in (
        "identity", "fields", "source_url", "step_id", "observed_excerpts", "observed_labels",
    )])


def bind_capture(memory, source, rows):
    """Bind the projection *before* classification. Only store opaque digests.

    The model receives a limited text preview. The complete fields were
    mapped from DOM segments by the capture engine and remain in the job.
    Headings, context lines and delimiters are never additional rows.
    """
    live = {row["id"] for row in memory["evidence"]}
    saved = {key: value for key, value in memory.get("capture_receipts", {}).items() if key in live}
    saved[source["id"]] = {
        "preview": _digest(source["quote"]),
        "records": {_row_binding(row): True for row in rows if row.get("step_id") == source["step_id"]},
    }
    memory["capture_receipts"] = saved


def backed_by_capture(row, source, bindings):
    """A required value appearing only on a different record is no support."""
    fields = row.get("fields", {})
    identity = row.get("identity") or next(iter(fields.values()), "")
    values = [identity, *fields.values()]
    excerpt = row.get("classification_evidence")
    if excerpt and excerpt not in row.get("observed_excerpts", list(fields.values())):
        return False
    if (not fields or source.get("url") != row.get("source_url") or not source.get("step_id")
            or source.get("step_id") != row.get("step_id") or row.get("classification", "match") != "match"
            or not all(isinstance(value, str) and value.strip() for value in values)):
        return False
    receipt = bindings.get(source.get("id"), {})
    return (receipt.get("records", {}).get(_row_binding(row)) is True
            and receipt.get("preview") == _digest(source["quote"]))


def collection_outcome(requirement, rows, evidence, supported, bindings, *, pending=()):
    """Reconcile each projected field, identity and citation with that step's source."""
    observations, records, sources = [], [], {}
    for row in evidence:
        key = row["id"]
        sources[key] = row
        observations.append({"id": key, "source": row.get("url"), "quote": row.get("quote"),
                             "verified": key in supported and bool(row.get("step_id"))})
    unsupported = False
    for row in rows:
        key = f"capture-{row.get('step_id')}"
        source = sources.get(key, {})
        fields = row.get("fields", {})
        identity = row.get("identity") or next(iter(fields.values()), "")
        valid = key in supported and backed_by_capture(row, source, bindings)
        unsupported |= not valid
        records.append({"id": identity, "fields": fields, "eligible": valid, "evidence_ids": [key]})
    state = assess({"required_count": requirement["minimum"], "records": records,
                    "evidence": observations, "pending_dependencies": list(pending)})
    if unsupported:
        state["missing"].append("source_binding")
    if state["duplicate_count"]:
        state["missing"].append("duplicate_identity")
    upper = requirement["maximum"]
    if upper is not None and len(records) > upper:
        state["missing"].append("maximum_count")
    if state["missing"] and state["outcome"] == "verified_complete":
        state["outcome"] = "unresolved"
    return state


def quantity_verdict(requirement, *, observations=(), records=(), supported=(), dataset_size=None, bindings=None):
    """Check a structured output or a dataset already bound to its owned hashes."""
    if dataset_size is None:
        return collection_outcome(requirement, records, observations, supported, bindings or {})
    if type(dataset_size) is not int or dataset_size < 0:
        raise ValueError("Invalid dataset size")
    missing = []
    if dataset_size < requirement["minimum"]:
        missing.append("record_count")
    if requirement["maximum"] is not None and dataset_size > requirement["maximum"]:
        missing.append("maximum_count")
    return {
        "outcome": "verified_complete" if not missing else "verified_partial" if dataset_size else "insufficient_evidence",
        "required_count": requirement["minimum"], "verified_count": dataset_size,
        "missing": missing, "duplicate_count": 0,
    }


def _adjudicate(task, job, result, *, publishable):
    """Summarize a terminal job under the job lock. Never authorizes publication."""
    result = result or {}
    memory, execution = task.memory, job.execution_state
    planning = memory.get("planning") or {}
    required = quantity_request(task.objective, task.options.get("success_criteria", []))
    count = 0
    unit = "claims"
    outcome = "verified_complete" if publishable else "failed"
    missing = []
    try:
        if required and result.get("structured_records"):
            checks = result.get("verification", {}).get("checks", [])
            proofs = {key for check in checks if check.get("met") is True for key in check["evidence_ids"]}
            checked = quantity_verdict(required, records=result["structured_records"], bindings=memory.get("capture_receipts"),
                                       observations=result["evidence"], supported=proofs)
            count, unit, missing = checked["verified_count"], "records", checked["missing"]
            if publishable:
                outcome = checked["outcome"]
        elif required and job.snapshot.get("extraction"):
            artifact = result.get("artifact") or {}
            count, unit = artifact.get("rows", len(execution.get("agent_record_scope") or {})), "records"
            checked = quantity_verdict(required, dataset_size=count)
            missing = checked["missing"]
            if publishable:
                outcome = checked["outcome"]
        elif publishable:
            unit = "records" if "directory" in result or result.get("structured_records") else "claims"
            count = len(result.get("structured_records") or result["claims"])
            if required:
                # A list of unsupported free-form assertions cannot substitute
                # for individually observed members of a counted collection.
                checked = quantity_verdict(required, dataset_size=count if "directory" in result else 0)
                count, outcome, missing = checked["verified_count"], checked["outcome"], checked["missing"]
        else:
            missing = ["verification"]
    except (KeyError, AttributeError, ValueError, TypeError, IndexError):
        outcome, missing, count = "unresolved", ["inconsistent_evidence"], 0
    if not publishable:
        retained = memory.get("research_partial") or {}
        verified = memory.get("quantity_review") or {}
        if (result.get("partial") and result.get("structured_records")
                and result.get("structured_records") == retained.get("structured_records")
                and required and verified.get("outcome") == "verified_partial"):
            retained_evidence = result.get("evidence", [])
            observed = {row["id"]: row for row in memory.get("evidence", [])}
            checked = quantity_verdict(
                required, records=result["structured_records"], observations=retained_evidence,
                bindings=memory.get("capture_receipts"),
                supported={proof["id"] for proof in retained_evidence if observed.get(proof["id"]) == proof},
            )
            count = min(verified["verified_count"], checked["verified_count"])
            outcome, missing, unit = "verified_partial" if count else "insufficient_evidence", checked["missing"], "records"
        elif (memory.get("claim_review") or {}).get("disputed"):
            outcome, missing = "unresolved", ["contradictions"]
        elif (planning.get("replans") or [{}])[-1].get("classification") in {
            "requires_authorization", "authorization_restriction", "policy_restriction",
        }:
            outcome, missing = "blocked_by_authorization", ["authorization"]
        elif memory.get("verification_feedback") or result.get("partial"):
            outcome, missing = "insufficient_evidence", ["verification"]
    from .effects import requested_changes, uncertain
    if uncertain(execution):
        outcome, missing = "external_outcome_unknown", ["receipt"]
    elif requested_changes(task) != {row["operation"] for row in execution.get("effect_ledger", {}).values()}:
        outcome, missing = "insufficient_evidence", ["receipt"]
    return {"outcome": outcome, "unit": unit, "verified_count": count,
            "required_count": required["minimum"] if required else None,
            "missing": missing, "version": 1}


def receipt_for(task, job, result, *, publishable):
    """Fail closed even if a damaged terminal snapshot cannot be projected."""
    try:
        return _adjudicate(task, job, result, publishable=publishable)
    except (KeyError, AttributeError, TypeError, ValueError, IndexError):
        from .effects import uncertain
        unknown = uncertain(job.execution_state or {})
        return {"outcome": "external_outcome_unknown" if unknown else "unresolved", "unit": "records",
                "verified_count": 0, "required_count": None, "missing": ["inconsistent_evidence"], "version": 1}
