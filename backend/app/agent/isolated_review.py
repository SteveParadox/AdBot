"""Recheck malformed group citations without accepting or clipping the group vote."""
from .budgeting import model_call_available
from .contracts import Verification
from .model import (ModelBudgetExceeded, ModelContextExceeded, ModelDeadlineExceeded, ModelError,
                    ModelRefusal, ModelUnclearRejection)
from .research import verification_failures


MAX_RECHECKS = 2


class InterruptedReview(Exception):
    """Carry a failed vote through normal critique before surfacing the provider error."""

    def __init__(self, error: ModelError, verification: Verification):
        super().__init__("Isolated claim review interrupted")
        self.error = error
        self.verification = verification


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
    used = getattr(runner, "isolated_reviews", 0)
    if not pending or type(used) is not int or not 0 <= used < MAX_RECHECKS:
        return verdict
    replacements = {}
    interrupted = None
    for label, claim, row in pending[:MAX_RECHECKS - used]:
        if not model_call_available(memory.get("adaptive_budget"), len(memory.get("model_requests", ())), "verify"):
            break
        isolated = {
            "objective": payload["objective"], "success_criteria": [label],
            "claims": [claim], "evidence": [row],
            "instructions": "Evaluate only whether the cited observation supports the entire claim. "
                            "Copy its criterion exactly. Objective coverage is evaluated separately.",
        }
        used += 1
        runner.isolated_reviews = used
        try:
            vote = await runner.ask_model("verify", isolated, Verification, wait_for_provider=False, isolated_review=True)
        except (ModelBudgetExceeded, ModelContextExceeded):
            break
        except (ModelDeadlineExceeded, ModelRefusal, ModelUnclearRejection):
            raise
        except ModelError as exc:
            interrupted = exc
            break
        if (verification_failures(vote, [label], claims[label], claims)
                or vote.checks[0].evidence_ids != claim["evidence_ids"]):
            break
        replacements[label] = vote.checks[0]
    if not replacements and interrupted is None:
        return verdict
    result = Verification(
        complete=interrupted is None and len(replacements) == len(pending),
        checks=[replacements.get(row.criterion, row) for row in verdict.checks],
        explanation="Objective checks retained. Grouped citations require separate claim approval.",
    )
    if interrupted is not None:
        raise InterruptedReview(interrupted, result) from interrupted
    return result
