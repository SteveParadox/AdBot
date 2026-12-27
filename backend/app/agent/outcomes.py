"""Independent adjudication of worker-owned observations and verification records.

No tool, model, or authorization client is available here. Callers construct
inputs from trusted state. A proposal cannot supply its own verified flags.
"""

from collections import defaultdict
import hashlib
import json
import math
from unicodedata import normalize

from .cardinality import quantity_request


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
            row.get("verified") is True and not row.get("conflicts")
            and bool(normalized(row.get("source"))) and bool(normalized(row.get("quote")))
        )
    grouped = defaultdict(list)
    for record in records:
        identifier = normalized(record.get("id"))
        if not identifier or type(record.get("eligible")) is not bool:
            raise ValueError("Missing identity or eligibility decision")
        grouped[identifier].append(record)
    verified = set()
    disputed = set()
    unsupported = False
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
            if record.get("eligible") is True:
                if (refs and all(observations.get(key) for key in refs)
                        and (not fields or any(_present(value) for value in fields.values()))
                        and all(_present(fields.get(key)) for key in required_fields)):
                    verified.add(identifier)
                else:
                    unsupported = True
        if identifier in verified and any(r.get("eligible") is False for r in copies):
            disputed.add(identifier)
    return verified - disputed, len(records) - len(grouped), disputed, unsupported


def _effect_requirement(external):
    """Absence means a read. A malformed request must never become a read."""
    if not isinstance(external, dict) or external.keys() - {"requested", "authorized", "status", "receipt_id"}:
        raise ValueError("Invalid effect requirement")
    requested = external.get("requested", False)
    authorized = external.get("authorized", False)
    status = external.get("status", "pending")
    if type(requested) is not bool or type(authorized) is not bool or (external and "requested" not in external):
        raise ValueError("Invalid effect flags")
    if status not in ("pending", "verified", "failed", "unknown", "in_flight"):
        raise ValueError("Invalid effect status")
    if not requested and (authorized or status != "pending" or "receipt_id" in external):
        raise ValueError("Unexpected effect evidence")
    return requested, status


def assess(params):
    """Apply the same completion lattice at proposal review and worker publication."""
    external = params.get("external", {})
    count = params.get("required_count", 1)
    missing = []
    verified = set()
    duplicates = 0
    try:
        if type(count) is not int or count < 1:
            raise ValueError("Invalid completion requirements")
        requested, effect = _effect_requirement(external)
        # A new requirement or a damaged checkpoint must not be treated
        # as an empty obligation just because its value is falsey.
        if (params.keys() - {"records", "evidence", "required_count", "required_fields", "required_ids",
                             "constraints", "verified_constraints", "required_artifacts", "verified_artifacts",
                             "pending_dependencies", "contradictions", "failed", "external"}
                or type(params.get("failed", False)) is not bool
                or not all(isinstance(params.get(key, []), list)
                           for key in ("records", "evidence", "pending_dependencies", "contradictions"))):
            raise ValueError("Inconsistent completion requirements")
        verified, duplicates, disputed, unsupported = _verified_rows(
            params.get("records", []), params.get("evidence", []), _identifiers(params.get("required_fields", [])),
        )
        required_ids = {normalized(k) for k in _identifiers(params.get("required_ids", []))}
        if len(verified) < count:
            missing.append("record_count")
        # Extra proposed records still belong to the delivered result.
        # Reaching a minimum cannot excuse a duplicate or unsupported row.
        if duplicates:
            missing.append("duplicate_identity")
        if unsupported:
            missing.append("unsupported_records")
        if not required_ids <= verified:
            missing.append("required_records")
        for need, met in (("constraints", "verified_constraints"), ("required_artifacts", "verified_artifacts")):
            if not _identifiers(params.get(need, [])) <= _identifiers(params.get(met, [])):
                missing.append(need)
        if params.get("pending_dependencies"):
            missing.append("dependencies")
        if params.get("contradictions") or disputed:
            missing.append("conflicts")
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
    if requirement.get("unresolved_scope"):
        state["missing"].append("count_scope")
    if unsupported:
        state["missing"].append("source_binding")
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
    if requirement.get("unresolved_scope"):
        missing.append("count_scope")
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
        if required and required.get("unit") == "claims":
            from .answer_scope import fact_verdict

            proofs = {key for check in result.get("verification", {}).get("checks", [])
                      if check.get("met") is True for key in check["evidence_ids"]}
            checked = fact_verdict(required, task.objective, task.options.get("success_criteria", []),
                                   result.get("claims", []), result.get("evidence", []), proofs)
            count, missing = checked["verified_count"], checked["missing"]
            if publishable:
                outcome = checked["outcome"]
        elif required and result.get("structured_records"):
            checks = result.get("verification", {}).get("checks", [])
            proofs = {key for check in checks if check.get("met") is True for key in check["evidence_ids"]}
            checked = quantity_verdict(required, records=result["structured_records"], bindings=memory.get("capture_receipts"),
                                       observations=result["evidence"], supported=proofs)
            count, unit, missing = checked["verified_count"], "records", checked["missing"]
            if publishable:
                outcome = checked["outcome"]
        elif required and job.snapshot.get("extraction"):
            # Only terminal_outputs can establish the exported selection.
            # The task's complete capture may include unselected records.
            unit = "records"
            if not publishable:
                missing = ["verification"]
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
                and verified.get("outcome") == "verified_partial"):
            retained_evidence = result.get("evidence", [])
            observed = {row["id"]: row for row in memory.get("evidence", [])}
            checked = quantity_verdict(
                required or {"minimum": 1, "maximum": None},
                records=result["structured_records"], observations=retained_evidence,
                bindings=memory.get("capture_receipts"),
                supported={proof["id"] for proof in retained_evidence if observed.get(proof["id"]) == proof},
            )
            count = min(verified["verified_count"], checked["verified_count"])
            missing = list(dict.fromkeys([*checked["missing"], *verified.get("missing", ())]))
            outcome, unit = "verified_partial" if count else "insufficient_evidence", "records"
        elif (memory.get("claim_review") or {}).get("disputed"):
            outcome, missing = "unresolved", ["contradictions"]
        elif (planning.get("replans") or [{}])[-1].get("classification") in {
            "requires_authorization", "authorization_restriction", "policy_restriction",
        }:
            outcome, missing = "blocked_by_authorization", ["authorization"]
        elif memory.get("verification_feedback") or result.get("partial"):
            outcome, missing = "insufficient_evidence", ["verification"]
    if result.get("structured_records"):
        from .qualification import consistent

        if not consistent(task.objective, memory, result):
            outcome, missing, count, unit = "unresolved", ["listing_conflict"], 0, "records"
    if publishable:
        from .deliverables import terminal_outputs
        dataset, outputs = terminal_outputs(task, job, result)
        if dataset is not None:
            count, unit = dataset.count, "records"
            if required:
                outputs.extend(quantity_verdict(required, dataset_size=count)["missing"])
        # The caller's positive signal cannot override explicit negative
        # review results, including when replaying receipts for learning.
        review = result.get("verification", {})
        if (result.get("partial") or review.get("complete", True) is not True
                or any(check.get("met") is not True for check in review.get("checks", []))
                or not (dataset or "directory" in result or result.get("claims") or result.get("structured_records"))):
            outputs.append("verification")
        if outputs:
            missing = list(dict.fromkeys([*missing, *outputs]))
            outcome = "unresolved"
            if {"source_binding", "source_authorization", "report_integrity"} & set(outputs):
                count = 0
    from .effects import covers_operations, uncertain
    if uncertain(execution):
        outcome, missing = "external_outcome_unknown", ["receipt"]
    else:
        ledger = execution.get("effect_ledger", {})
        # A denied operation without a dispatch produces no receipt.
        # Review any recorded activity even if a later step was blocked.
        if (ledger or outcome != "blocked_by_authorization") and not covers_operations(ledger, task):
            outcome, missing = "insufficient_evidence", ["receipt"]
    return {"outcome": outcome, "unit": unit, "verified_count": count,
            "required_count": required["minimum"] if required else None,
            "missing": missing, "version": 1}


def receipt_for(task, job, result, *, publishable):
    """Fail closed even if a damaged terminal snapshot cannot be projected."""
    try:
        from .adaptive.contract import bound, validate_scope
        if bound(job, task):
            from .effects import uncertain
            definition = validate_scope(task.memory, job, task)
            unknown = uncertain(job.execution_state or {})
            return {
                "outcome": "external_outcome_unknown" if unknown else "insufficient_evidence",
                "unit": "records", "verified_count": 0, "required_count": definition.minimum,
                "missing": ["receipt" if unknown else "verification"], "version": 1,
                "evaluator_digest": definition.identity, "revision": definition.revision,
            }
        return _adjudicate(task, job, result, publishable=publishable)
    except (KeyError, AttributeError, TypeError, ValueError, IndexError):
        from .effects import uncertain
        unknown = uncertain(job.execution_state or {})
        return {"outcome": "external_outcome_unknown" if unknown else "unresolved", "unit": "records",
                "verified_count": 0, "required_count": None, "missing": ["inconsistent_evidence"], "version": 1}
