"""Task-scoped deterministic restrictions. Never expands network permission."""
from hashlib import sha256
from urllib.parse import parse_qsl, unquote, urlsplit

from ..public_urls import sensitive_url
from ..security import PolicyError, normalize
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


def _endpoint(url):
    # A GET submission replaces the action query. Ignore query values and
    # fragments and keep the normalized authority and path bound together.
    parts = urlsplit(normalize(url.split("#", 1)[0].split("?", 1)[0]))
    return (parts.scheme, parts.netloc, unquote(parts.path))


def _key(endpoint, field):
    return sha256(repr((*endpoint, field)).encode("utf-8", "surrogatepass")).hexdigest()


def observed_query_keys(elements):
    """Bind observed GET inputs to their exact endpoints without storing form data."""
    forms = {}
    for element in elements:
        if not (owner := element.get("query_owner")):
            continue
        # Owner tokens are unique only within a single frame.
        identity = (element.get("frame", {}).get("id"), owner)
        names, endpoints = forms.setdefault(identity, (set(), set()))
        if name := element.get("query_parameter"):
            names.add(name)
        form = element["form"]
        if form["method"] == "GET":
            try:
                endpoints.add(_endpoint(form["action"]))
            except ValueError:
                continue  # Invalid addresses cannot be admitted by the network policy.
    keys = set()
    for names, endpoints in forms.values():
        for endpoint in endpoints:
            for name in names:
                keys.add(_key(endpoint, name))
                if len(keys) > MAX_RESTRICTIONS:
                    return sorted(keys)  # Restricted tasks fail closed at admission.
    return sorted(keys)


def query_restricted(state, url):
    keys = state.get("search_query_keys")
    if not keys or "?" not in url:
        return False
    try:
        endpoint = _endpoint(url)
    except ValueError:
        # Candidate lists may also contain non-HTTP links such as mailto.
        # The ordinary destination policy remains mandatory for dispatch.
        return False
    # parse_qsl decodes percent escapes and form spaces and preserves repeats.
    fields = parse_qsl(urlsplit(url).query, keep_blank_values=True)
    return any(_key(endpoint, name) in keys for name, _ in fields)


def destination_restricted(memory, url):
    denied = memory.get("policy_restrictions")
    return bool((denied and canonical_url(url) in denied) or query_restricted(memory, url))


def restrict_search_destinations(memory, spec, observation):
    """Keep an owner's prohibition across route changes and retries.

    Observations can only narrow scope. Ineligibility for an automatic
    query alone does not imply a ban on ordinary navigation.
    """
    from .discovery import search_destinations, search_navigation_limit

    if limit := search_navigation_limit(spec["objective"], spec["success_criteria"]):
        keys = set(memory.get("search_query_keys", ()))
        keys.update(observation.get("search_query_keys", ()))
        if len(keys) > MAX_RESTRICTIONS:
            raise PolicyError("Search restriction registry exhausted")
        if keys:
            memory["search_query_keys"] = sorted(keys)
        restrictions = memory.setdefault("policy_restrictions", {})
        for key in search_destinations(observation, limit):
            if not sensitive_url(key):
                _restrict(restrictions, key, "authorization_restriction")
        # Remove stale candidates before the plan and its source list are
        # persisted together. Recheck at dispatch even after this pruning.
        if (restrictions or keys) and (frontier := memory.get("discovery_frontier")):
            memory["discovery_frontier"] = {
                key: record for key, record in frontier.items()
                if not destination_restricted(memory, key) and not destination_restricted(memory, record["url"])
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
    if key in restrictions or query_restricted(memory, url):
        memory["policy_denial_attempts"] = memory.get("policy_denial_attempts", 0) + 1
        reason = restrictions.get(key, "authorization_restriction")
        raise PolicyError("Known deterministic policy restriction: " + reason)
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
    return [element for element in elements if not element.get("href")
            or not destination_restricted(memory, element["href"])]
