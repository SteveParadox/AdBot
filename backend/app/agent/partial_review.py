"""Retain verified research progress without overriding negative claim checks."""
from collections import defaultdict

from .progress import source_partial


def _responsive(spec, rows):
    """Partial work can cover any requested facet. It cannot change the subject."""
    from ..research.coverage import facet_hits, passages
    from ..research.requirements import answer_required, facets

    objective = spec.get("objective", "")
    context = facets(objective)
    requested = set(context) if answer_required(objective) else set()
    for rule in spec.get("success_criteria", ()):
        if rule != objective and answer_required(rule):
            requested.update(facets(rule, context=context))
    if not requested:
        # Comparisons, quantities and free-form tasks have their own checks.
        return set(rows)
    excerpts = passages(rows)
    return {key for facet in requested for key in facet_hits(facet, excerpts)}


def public_partial(task):
    """Recheck restored excerpts before returning a failed job's result."""
    memory = task.memory
    partial = memory["research_partial"]
    if partial.get("structured_records") or not partial.get("claims"):
        return partial
    criteria = task.options.get("success_criteria") or [task.objective]
    live = memory.get("evidence", [])
    from .source_scope import supported as source_supported
    if not source_supported({"objective": task.objective, "success_criteria": criteria}, memory, live):
        return source_partial(live, criteria)
    if memory.get("claim_review", {}).get("disputed"):
        return source_partial(live, criteria)
    observed = {row["id"]: row for row in live}
    rows = {row["id"]: row for row in partial.get("evidence", ()) if observed.get(row["id"]) == row}
    allowed = _responsive({"objective": task.objective, "success_criteria": criteria}, rows)
    allowed.difference_update(memory.get("withheld_research_evidence", ()))
    ids = {key for claim in partial["claims"] for key in claim.get("evidence_ids", ())
           if key in allowed and claim["text"] == rows[key]["quote"]}
    if not ids:
        return source_partial(live, criteria)
    review = partial.get("verification", {})
    checks = review.get("supported_criteria", {})
    supported = {rule: refs for rule, refs in checks.items() if refs and set(refs) <= ids}
    return _partial(rows, ids, supported, [*criteria, *checks, *review.get("missing_criteria", ())])


def withhold_unbound(memory, claims, evidence):
    """A fabricated ID cannot be repaired implicitly by an objective-only review."""
    withheld = set(memory.get("withheld_research_evidence", []))
    for claim in claims:
        proposed = set(claim.evidence_ids)
        if not proposed <= evidence.keys():
            withheld.update(proposed & evidence.keys())
            withheld.update(key for key, row in evidence.items() if row["quote"] == claim.text)
    memory["withheld_research_evidence"] = sorted(withheld & evidence.keys())


def _eligible(memory, claim_checks, checks, offered, evidence):
    withheld = set(memory.get("withheld_research_evidence", [])) & evidence.keys()
    approved, rejected, literal = set(), set(), set()
    analyst = {issue["claim"] for issue in memory.get("claim_review", {}).get("findings", [])
               if issue.get("role") == "analyst"}
    for number, (criterion, allowed) in enumerate(claim_checks.items(), 1):
        check = checks.get(criterion)
        cited = set(check.evidence_ids) if check and check.met else set()
        if not cited <= offered & allowed:
            cited.clear()
        approved.update(cited)
        # A deterministic veto of a proposed paraphrase can leave its
        # different, literal quotation intact. Only a separate positive
        # objective review can retain that quotation as an excerpt.
        fallback = set()
        if number in analyst and check and not check.met:
            fallback = {key for key in allowed & offered & evidence.keys()
                        if criterion.partition(": ")[2] != evidence[key]["quote"]}
            literal.update(fallback)
        rejected.update(allowed - cited - fallback)
    # Preserve earlier denials through later objective-only reviews. Only
    # a new, unambiguous claim-level approval can clear a prior veto.
    withheld = (withheld - approved) | (rejected & evidence.keys())
    if withheld or "withheld_research_evidence" in memory:
        memory["withheld_research_evidence"] = sorted(withheld)
    eligible = (offered - withheld) & evidence.keys()
    if claim_checks:
        eligible &= approved | literal
    return eligible, withheld, approved - withheld


def retain_progress(memory, verification, criteria, offered, claim_checks, supports):
    if memory.get("claim_review", {}).get("disputed"):
        memory["research_partial"] = source_partial(memory["evidence"], criteria)
        memory["research_partial"]["verification"]["explanation"] = (
            "Conflicting observations remain unresolved. Retained excerpts are unverified."
        )
        return
    evidence = {row["id"]: row for row in memory["evidence"]}
    votes = defaultdict(list)
    for row in verification.checks:
        votes[row.criterion].append(row)
    checks = {rule: rows[0] for rule, rows in votes.items() if len(rows) == 1}
    eligible, withheld, approved = _eligible(memory, claim_checks or {}, checks, offered, evidence)
    prior = memory.get("research_partial", {})
    earlier = {key for claim in prior.get("claims", []) for key in claim.get("evidence_ids", [])
               if key in evidence and evidence[key]["quote"] == claim["text"]}
    responsive = _responsive(memory.get("planning", {}).get("specification", {}),
                             {key: evidence[key] for key in eligible | earlier})
    earlier &= responsive
    eligible &= responsive
    approved &= responsive
    supported = {rule: ids for rule, ids in prior.get("verification", {}).get("supported_criteria", {}).items()
                 if rule in criteria and set(ids) <= earlier - withheld}
    for criterion in criteria:
        check = checks.get(criterion)
        if check and check.met and set(check.evidence_ids) <= offered:
            ids = [key for key in check.evidence_ids if key in eligible]
            if ids and supports(check.model_copy(update={"evidence_ids": ids}), eligible):
                supported[criterion] = ids
                continue
        if set(supported.get(criterion, [])) <= offered:
            supported.pop(criterion, None)
    ids = (approved | earlier | {key for values in supported.values() for key in values}) - withheld
    if not ids:
        memory.pop("research_partial", None)
        return
    memory["research_partial"] = _partial(evidence, ids, supported, criteria)


def _partial(evidence, ids, supported, criteria):
    from .research import evidence_scope

    selected = [row for key, row in evidence.items() if key in ids]
    groups = defaultdict(list)
    for row in selected:
        # Group literal repeats only after each observation passed review.
        # Preserve provenance and distinguish otherwise identical field values.
        key = (row["quote"], evidence_scope(row), row.get("heading"), row.get("record_subject"))
        groups[key].append(row["id"])
    return {
        "partial": True,
        "claims": [{"text": key[0], "evidence_ids": refs[start:start + 20]}
                   for key, refs in groups.items() for start in range(0, len(refs), 20)],
        "evidence": selected,
        "verification": {"complete": False, "explanation": "The retained excerpts do not establish full completion.",
                         "supported_criteria": supported,
                         "missing_criteria": [rule for rule in dict.fromkeys(criteria) if rule not in supported]},
    }
