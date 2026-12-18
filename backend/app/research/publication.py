"""Public research checks run inside the worker's existing publication fence."""

from datetime import datetime, timezone

from sqlalchemy import select

from ..agent.review_protocol import digest
from ..db import ResearchConversation
from .contracts import Mode, Question
from .integrity import claim_freshness, offer_is_current
from .shopping_review import current_review


LIMITS = {
    "model_calls": "calls", "tokens_charged": "tokens", "search_requests": "requests",
    "pages_attempted": "pages", "browser_attempts": "browsers",
}


def within_budget(usage, budget):
    for counter, limit in LIMITS.items():
        amount = usage.get(counter, 0)
        if type(amount) is not int or not 0 <= amount <= budget[limit]:
            return False
    return True


def authorized(session, job, task, runner, now):
    """Check both the submitted envelope and the live worker's effective scope."""
    if (job.status not in {"running", "paused"} or job.website_id is not None
            or job.owner != runner.owner or job.started_at != runner.started
            or task.conversation_id != runner.conversation or task.intent != runner.intent
            or task.mode != runner.mode or runner.question.conversation_id not in (None, task.conversation_id)
            or Question.model_validate(task.question) != runner.question
            or digest(task.budget) != digest(runner.budget.model_dump())
            or runner.deadline != job.started_at + task.budget["seconds"] or runner.deadline <= now
            or digest(task.usage) != digest(runner.usage) or not within_budget(task.usage, task.budget)):
        return False
    # Older conversations can predate persistent context snapshots.
    if "research_context" in job.snapshot and digest(job.snapshot["research_context"]) != digest(runner.context):
        return False
    owner = session.scalar(select(ResearchConversation.owner).where(
        ResearchConversation.id == task.conversation_id).with_for_update(read=True))
    return owner == job.owner


def matches_result(runner, result):
    try:
        return isinstance(result, dict) and digest(result) == runner.result_digest
    except (TypeError, ValueError, OverflowError, RecursionError):
        return False


def publishable(runner, now):
    """Reject changed projections including partial answers and aged observations."""
    result = runner.result
    if not matches_result(runner, result):
        return False
    if result.get("quality") not in ("complete", "partial"):
        return False
    verdict = result.get("verification")
    complete = result["quality"] == "complete"
    if (not isinstance(verdict, dict) or "outcome" not in verdict or verdict.get("complete") is not complete
            or (verdict.get("outcome") == "verified_complete") != complete):
        return False
    if runner.mode == Mode.SHOPPING:
        try:
            if not current_review(runner):
                return False
        except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError, RecursionError):
            # A malformed projection cannot bypass the evidence fence.
            return False
    return observations_current(runner, now)


def observations_current(runner, now):
    """Check dates again after storage waits without repeating model or coverage work."""
    result = runner.result
    window = runner.context["freshness"]
    if not window and not result["products"] and not any("offer_observation" in r for r in result["evidence"]):
        return True
    instant = datetime.fromtimestamp(now, timezone.utc)
    evidence = {row["id"]: row for row in result["evidence"]}
    sources = {row["id"]: row for row in result["sources"]}
    for claim in result["claims"]:
        ids = claim["evidence"]
        if window and claim_freshness(ids, evidence, sources, window, instant) != claim["freshness"]:
            return False
        for identifier in ids:
            offer = evidence[identifier].get("offer_observation", {})
            if offer.get("volatile_fields") and not offer_is_current(
                    offer.get("observed_at"), offer.get("valid_until"), instant):
                return False
    return all(offer_is_current(row["offer_observed_at"], row.get("offer_valid_until"), instant)
               for row in result["products"] if row.get("price") is not None or row.get("availability"))
