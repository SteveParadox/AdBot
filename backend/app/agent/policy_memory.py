"""Task-scoped deterministic restrictions. Never expands network permission."""
from ..public_urls import sensitive_url
from ..security import PolicyError
from .progress import canonical_url

MAX_RESTRICTIONS = 128


class PreflightUnavailable(PolicyError):
    """The destination check could not finish. No action was admitted."""


def _restrict(restrictions, key, reason):
    if key in restrictions:
        return
    if len(restrictions) >= MAX_RESTRICTIONS:
        raise PolicyError("Policy restriction registry exhausted; no safe repeated discovery")
    restrictions[key] = reason


def restrict_search_destinations(memory, spec, observation):
    """Keep an owner's prohibition across route changes and retries.

    Observations can only narrow scope. Ineligibility for an automatic
    query alone does not imply a ban on ordinary navigation.
    """
    from .discovery import search_destinations, search_navigation_limit

    if limit := search_navigation_limit(spec["objective"], spec["success_criteria"]):
        restrictions = memory.setdefault("policy_restrictions", {})
        for key in search_destinations(observation, limit):
            if not sensitive_url(key):
                _restrict(restrictions, key, "authorization_restriction")
        # Remove stale candidates before the plan and its source list are
        # persisted together. Recheck at dispatch even after this pruning.
        if restrictions and (frontier := memory.get("discovery_frontier")):
            memory["discovery_frontier"] = {
                key: record for key, record in frontier.items()
                if canonical_url(key) not in restrictions
                and canonical_url(record["url"]) not in restrictions
            }


def category(exc):
    if not isinstance(exc, PolicyError):
        return None
    message = str(exc).casefold()
    if "robots.txt unavailable" in message:
        return None
    if "robots" in message:
        return "robots_restriction"
    if any(term in message for term in ("allowlist", "authorized", "authorization", "scope")):
        return "authorization_restriction"
    return "policy_restriction"


async def preflight(memory, url, permitted):
    if sensitive_url(url):
        raise PolicyError("Destination is unsuitable for public navigation")
    try:
        key = canonical_url(url)
    except ValueError as exc:
        raise PolicyError("Invalid URL") from exc
    restrictions = memory.setdefault("policy_restrictions", {})
    if key in restrictions:
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        raise PolicyError("Known deterministic policy restriction: " + restrictions[key])
    try:
        return await permitted(url)
    except PolicyError as exc:
        restriction = category(exc)
        if restriction is None:
            raise PreflightUnavailable(str(exc)) from exc
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        _restrict(restrictions, key, restriction)
        raise


def available_elements(memory, elements):
    denied = memory.get("policy_restrictions", {})
    return [element for element in elements if not element.get("href")
            or canonical_url(element["href"]) not in denied]
