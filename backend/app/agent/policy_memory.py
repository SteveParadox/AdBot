"""Task-scoped deterministic restrictions; never expands network permission."""
from ..security import PolicyError
from .progress import canonical_url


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
            raise
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        if len(restrictions) >= 128:
            raise PolicyError("Policy restriction registry exhausted; no safe repeated discovery") from exc
        restrictions[key] = restriction
        raise


def available_elements(memory, elements):
    denied = memory.get("policy_restrictions", {})
    return [element for element in elements if not element.get("href")
            or canonical_url(element["href"]) not in denied]
