"""Retain verified research progress without overriding negative claim checks."""
from collections import defaultdict

from .progress import source_partial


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
    selected = [row for key, row in evidence.items() if key in ids]
    memory["research_partial"] = {
        "partial": True,
        "claims": [{"text": row["quote"], "evidence_ids": [row["id"]]} for row in selected],
        "evidence": selected,
        "verification": {"complete": False, "explanation": "The retained excerpts do not establish full completion.",
                         "supported_criteria": supported,
                         "missing_criteria": [criterion for criterion in criteria if criterion not in supported]},
    }
