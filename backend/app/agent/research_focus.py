"""Target unanswered research branches without granting a navigation or publication right."""
from urllib.parse import urlsplit

from ..document_status import usable_document
from ..research.coverage import facet_hits, passages
from ..research.requirements import facets, terms
from .adaptation import observed_frontier
from .answer_scope import distinguishing_terms
from .budgeting import model_call_available
from .discovery import frontier_candidate
from .research import destination_key


def _branches(spec):
    """Stable positions derived only from the immutable question and criteria."""
    objective = spec["objective"]
    context = facets(objective)
    needs = list(context)
    for rule in spec["success_criteria"]:
        if rule != objective:
            needs.extend(facets(rule, context=context))
    branches = [(item.subject | item.predicate, item, None) for item in dict.fromkeys(needs)
                if item.kind != "unresolved" and item.predicate]
    if len(branches) < 2 and len(spec["success_criteria"]) > 1:
        branches = [(terms(" ".join(distinguishing_terms(spec, rule))), None, rule)
                    for rule in spec["success_criteria"]]
    if len(branches) == 1:
        _, facet, _ = branches[0]
        return [(facet.predicate, facet, None)]
    return branches if len(branches) <= 16 else []


def _index(frontier, page, branches):
    """Store only objective positions per previously eligible URL, never page instructions."""
    distinct = [words.difference(*(other for j, (other, _, _) in enumerate(branches) if j != i))
                for i, (words, _, _) in enumerate(branches)]
    for item in frontier.values():
        if item.get("observed_on") == page["url"]:
            item.pop("branches", None)  # A re-render may remove or disable a previous control.
    for element in page.get("elements", ()):
        href = element.get("href")
        if (not href or element.get("role") != "link" or not element.get("ordinary_link")
                or not element.get("actionable") or element.get("visible") is not True
                or any(element.get(k) for k in ("form", "frame", "disabled", "sensitive", "blocked_by_modal",
                                                "ambiguous"))):
            continue
        try:
            item = frontier.get(destination_key(href))
        except ValueError:
            continue
        if not item or item["url"] != href or item.get("observed_on") != page["url"]:
            continue
        label = terms(element.get("name") or "") | terms(urlsplit(href).path)
        hits = [i for i, words in enumerate(distinct) if words & label]
        # A subject and property can each recur across several branches
        # while their conjunction still identifies exactly one of them.
        complete = [i for i, (words, _, _) in enumerate(branches) if words and words <= label]
        if len(complete) == 1:
            hits = complete
        if hits:
            item["branches"] = hits


def disputed_ids(memory):
    """Bring both sides of prior disagreements back into a bounded review window."""
    review = memory.get("claim_review", {})
    if not review.get("disputed"):
        return []
    claims = memory.get("verification_feedback", {}).get("claims", ())
    ids = []
    for item in review.get("findings", ())[:12]:
        if item["role"] not in {"critic", "researcher", "reconciler"}:
            continue
        ids.extend(item["evidence"][:2])
        if 1 <= item["claim"] <= len(claims):
            ids.extend(claims[item["claim"] - 1]["cited_ids"][:2])
    return list(dict.fromkeys(ids))


def focused_read(memory, page, policy, excluded):
    """Prefer an already eligible source for a specific gap over premature synthesis."""
    planning = memory["planning"]
    spec = planning["specification"]
    frontier = observed_frontier(memory)
    if (not frontier or spec.get("constraints") or page.get("blocking_modal")
            or not model_call_available(memory.get("adaptive_budget"), len(memory.get("model_requests", ())), "synthesize")
            or any(d.get("visible") for d in page.get("dialogs", ()))
            or not usable_document(page.get("http_status"))):
        return None
    branches = _branches(spec)
    disputed = set(disputed_ids(memory))
    if not branches or (len(branches) == 1 and not disputed):
        return None
    _index(frontier, page, branches)
    rows = {row["id"]: row for row in memory.get("evidence", ())}
    if not rows:
        return None
    excerpts = passages(rows)
    criteria = memory.get("research_coverage", {}).get("criteria", {})
    hits = [facet_hits(facet, excerpts) if facet else set(criteria.get(rule, ())) & rows.keys()
            for _, facet, rule in branches]
    gaps = {i for i, keys in enumerate(hits) if not keys or keys & disputed}
    if not gaps or (not disputed and not any(hits)):
        return None
    visited = set(memory.get("visited_urls", ()))
    candidates = {k: item for k, item in frontier.items()
                  if item.get("observed_on") in visited and gaps.intersection(item.get("branches", ()))}
    return frontier_candidate(candidates, page, policy, excluded)
