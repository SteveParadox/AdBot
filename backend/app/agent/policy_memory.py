"""Task-scoped deterministic restrictions; never expands network permission."""
from ..security import PolicyError
from .progress import canonical_url


def category(exc):
    if not isinstance(exc, PolicyError):
        return None
    message = str(exc).casefold()
    if "robots" in message:
        return "robots_restriction"
    if any(term in message for term in ("allowlist", "authorized", "authorization", "scope")):
        return "authorization_restriction"
    return "policy_restriction"


async def preflight(memory, url, permitted):
    key = canonical_url(url)
    restrictions = memory.setdefault("policy_restrictions", {})
    if key in restrictions:
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        raise PolicyError("Known deterministic policy restriction: " + restrictions[key])
    try:
        await permitted(url)
    except PolicyError as exc:
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        if len(restrictions) >= 128:
            raise PolicyError("Policy restriction registry exhausted; no safe repeated discovery") from exc
        restrictions[key] = category(exc)
        raise


def available_elements(memory, elements):
    denied = memory.get("policy_restrictions", {})
    return [element for element in elements if not element.get("href")
            or canonical_url(element["href"]) not in denied]
