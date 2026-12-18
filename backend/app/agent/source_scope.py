"""Bind a single-source factual request to a rendered, authorized document.

The source comes from the literal task, never a proposed plan or a quote.
A link can identify an opaque path on a site with a shared document title.
Retain its step for independent replay at publication, not a second raw URL.
"""

import re
from urllib.parse import unquote, urlsplit

from ..document_status import usable_document
from .discovery import requested_link, source_names
from .research import destination_key, rendered_context
from .review_protocol import digest, observed_context
from .routing import QUESTION_PREFIX, factual_question

_REFERENCE = re.compile(
    r"\b(?:according to|based on|as reported by|(?:use|cite) only|only (?:use|cite)) "
    r"([^.,?!;]{1,140})[.?!]?$", re.I,
)
# A reference to a presentation format alone supplies no document identity.
_GENERIC = re.compile(
    r"(?:(?:the|a|this|that|current|provided|summary|reference|above|following) )*"
    r"(?:table|page|chart|data|source|document|site|website|text|profile|article|report)", re.I,
)
_LIVE = re.compile(r"\b(?:current(?:ly)?|now|today|latest|presently|up[- ]to[- ]date|right now)\b", re.I)


def required_source(objective, criteria=()):
    """Read the open directive and attribution separately from the route.

    Multiple distinct named requirements are never silently reduced to the
    first one. This shortcut only supports a single identifiable document.
    """
    if not objective or ("?" not in objective and not factual_question(objective, compound=True)):
        return None
    names = {}
    for text in dict.fromkeys((objective, *criteria)):
        text = " ".join(text.split())
        prefix = re.match(QUESTION_PREFIX, text, re.I)
        candidates = [prefix["destination"]]
        # 'In 2004, ...' and 'On Monday, ...' are not document directives.
        if (prefix["attribution"] or "").lower() not in {"in", "on"}:
            candidates.append(prefix["reference"])
        if match := _REFERENCE.search(text.split("?", 1)[0]):
            candidates.append(match[1])
        for value in candidates:
            if value and not _GENERIC.fullmatch(value):
                names[tuple(source_names(value)[0])] = value
    if len(names) > 1:
        raise ValueError("Different required sources need separate evidence checks")
    return next(iter(names.values()), None)


def _location(page):
    return digest(destination_key(page["url"]))


def _matches(name, page, anchor):
    if not usable_document(page.get("http_status")):
        return False
    if anchor and _location(page) != anchor["location"]:
        return False
    full, short = source_names(name)
    if not full:
        return False
    title = page.get("title", "")
    leaf = unquote(urlsplit(page["url"]).path.rstrip("/").rsplit("/", 1)[-1])
    leaf = re.sub(r"\.html?$", "", leaf, flags=re.I)
    labels = [source_names(s)[0] for s in (title, leaf)]
    # Keep names, versions and qualifiers intact. A conflicting surface
    # (e.g. title with a different edition) vetoes even a matching link.
    if any(set(label).intersection(short) and label not in (short, full) for label in labels):
        return False
    if full in labels:
        return True
    if short != full and short in labels:
        # A request may append a page type to a proper name. Require an
        # observed qualifier outside that closed presentation vocabulary.
        return (full[len(short):] in (["profile"], ["author", "profile"], ["page"])
                or any(f" {' '.join(full)} " in f" {' '.join(source_names(chunk['quote'])[0])} "
                       for chunk in page.get("research_chunks", ())))
    return bool(anchor and anchor.get("link_step") and (
        not title or anchor["shared_title"] == digest(title)
    ))


def bind_link(memory, before, after, step_id, destination):
    """Only called after executing the unique requested ordinary link."""
    if (usable_document(before.get("http_status")) and usable_document(after.get("http_status"))
            and destination_key(after["url"]) == destination_key(destination)):
        memory["source_anchor"] = {
            "location": _location(after), "link_step": step_id,
            "shared_title": digest(before.get("title", "")),
        }


def _fingerprint(row):
    return digest([row["quote"], observed_context(row)])


def observe(memory, name, page):
    """Track the latest read of a required URL without replacing history."""
    if not name:
        return True
    anchor = memory.get("source_anchor")
    accepted = _matches(name, page, anchor)
    if accepted and not anchor:
        anchor = memory["source_anchor"] = {"location": _location(page)}
    if anchor and anchor["location"] == _location(page):
        spec = memory["planning"]["specification"]
        if _LIVE.search(" ".join((spec["objective"], *spec.get("success_criteria", ())))):
            anchor["current"] = [
                _fingerprint({**chunk, **rendered_context(chunk, page.get("title", ""))})
                for chunk in page.get("research_chunks", ())
            ] if accepted else []
    return accepted


def supported(spec, memory, rows):
    """A stored citation must still point at the user's requested source."""
    objective, criteria = spec.get("objective", ""), spec.get("success_criteria", ())
    if not required_source(objective, criteria):
        return True
    anchor = memory.get("source_anchor")
    if not anchor:
        return False
    live = _LIVE.search(" ".join((objective, *criteria)))
    return bool(rows) and all(_location(row) == anchor["location"] and (
        not live or _fingerprint(row) in anchor.get("current", ())
    ) for row in rows)


def confirmed(session, task, runner):
    """Reconstruct named-source identity from this job's durable steps."""
    from ..db import AgentStep

    name = required_source(task.objective, task.options.get("success_criteria", ()))
    if not name:
        return True
    memory = task.memory
    anchor = memory.get("source_anchor")
    if not anchor:
        return False
    if key := anchor.get("link_step"):
        step = session.get(AgentStep, key)
        if not step or step.job_id != task.job_id or step.status != "succeeded":
            return False
        decision = requested_link(step.observation, name, runner.policy, ())
        if (not decision or step.decision.get("decision") != "NAVIGATE"
                or step.decision.get("url") != decision.url
                or digest(destination_key(decision.url)) != anchor["location"]
                or digest(step.observation.get("title", "")) != anchor["shared_title"]):
            return False
    rows = (runner.verified_result or {}).get("evidence", ())
    for row in rows:
        step = session.get(AgentStep, row["step_id"])
        if not step or step.job_id != task.job_id:
            return False
        pages = (step.observation, step.outcome.get("evidence_observation", {}))
        if not any(page.get("url") == row["url"] and page.get("title", "") == row.get("source_title", "")
                   and _matches(name, page, anchor) and any(
                       chunk["quote"] == row["quote"] for chunk in page.get("research_chunks", ()))
                   for page in pages):
            return False
    return supported({"objective": task.objective, "success_criteria": task.options.get("success_criteria", ())},
                     memory, rows)
