"""Recheck malformed group citations without accepting or clipping the group vote."""
from .contracts import Verification
from .model import ModelBudgetExceeded, ModelContextExceeded
from .research import verification_failures


MAX_RECHECKS = 2


def _candidates(payload, claims, verdict):
    """Confine recovery to unambiguous, independently observed literal excerpts."""
    rows = {row["id"]: row for row in payload["evidence"]}
    criteria = payload["success_criteria"]
    # Validate everything except claim-specific ownership. Negative, missing,
    # repeated and invented votes are not grouping errors.
    if (len(rows) != len(payload["evidence"]) or len(set(criteria)) != len(criteria)
            or len(criteria) <= len(claims) or verification_failures(verdict, criteria, rows.keys(), {})):
        return []
    proposals = {f"Claim {i}: {claim['text']}": claim for i, claim in enumerate(payload["claims"], 1)}
    if claims.keys() != proposals.keys():
        return []
    assigned = set().union(*claims.values())
    if len(assigned) != len(claims) or not assigned <= rows.keys():
        return []
    pending = []
    votes = {check.criterion: check for check in verdict.checks}
    for label, own in claims.items():
        claim = proposals[label]
        if len(own) != 1 or claim["evidence_ids"] != list(own):
            return []
        row = rows[claim["evidence_ids"][0]]
        ids = votes[label].evidence_ids
        cited = set(ids)
        if (row["quote"] != claim["text"] or len(cited) != len(ids)
                or not own <= cited <= assigned):
            return []
        if own != cited:
            pending.append((label, claim, row))
    return pending


async def recheck_grouped(runner, payload, claims, verdict):
    """Replace only independently affirmed votes before normal full-pool critique."""
    memory = runner.memory
    if (memory.get("claim_review", {}).get("disputed") or memory.get("withheld_research_evidence")
            or payload.get("artifact")):
        return verdict
    pending = _candidates(payload, claims, verdict)
    remaining = MAX_RECHECKS - memory.get("isolated_reviews", 0)
    if not pending or remaining <= 0:
        return verdict
    replacements = {}
    for label, claim, row in pending[:remaining]:
        isolated = {
            "objective": payload["objective"], "success_criteria": [label],
            "claims": [claim], "evidence": [row],
            "instructions": "Evaluate only whether the cited observation supports the entire claim. "
                            "Copy its criterion exactly. Objective coverage is evaluated separately.",
        }
        memory["isolated_reviews"] = memory.get("isolated_reviews", 0) + 1
        try:
            vote = await runner.ask_model("verify", isolated, Verification, wait_for_provider=False)
        except (ModelBudgetExceeded, ModelContextExceeded):
            break
        if (not verification_failures(vote, [label], claims[label], claims)
                and vote.checks[0].evidence_ids == claim["evidence_ids"]):
            replacements[label] = vote.checks[0]
    if not replacements:
        return verdict
    return Verification(
        complete=len(replacements) == len(pending),
        checks=[replacements.get(row.criterion, row) for row in verdict.checks],
        explanation="Objective checks retained. Grouped citations require separate claim approval.",
    )
