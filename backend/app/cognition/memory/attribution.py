"""Keep short, literal fields bound to an observed entity throughout recall.

An objective can restrict which observation is relevant. It cannot supply a
missing subject, or turn a document title into evidence for an arbitrary claim.
"""
from collections import defaultdict
import re

from sqlalchemy import select

from ...db import AgentStep
from ...document_status import usable_document
from ...extraction.privacy import private_text
from ...public_urls import credential_name

UNDATED = "Undated finding, recheck before use: "
_FIELD = re.compile(r"^([^:=\r\n]{1,80})(?::[ \t]+|(?<!\d):(?!//)|=[ \t]*)(\S[^\r\n]*)$")
_LEAD = re.compile(
    r"^(?:please )?(?:(?:what(?: is| are|'s)|which|show(?: me)?|tell me|find|look up|get) )?"
)
_CONNECTOR = re.compile(r" of | for |'s |: ")


def _words(text):
    return " ".join(text.casefold().split()) if isinstance(text, str) else ""


def _core(query):
    request = _words(query).replace("’", "'").removesuffix("?").rstrip()
    return _LEAD.sub("", request, count=1)


def targets(query):
    """Bound candidate interpretations, then compare against observed pairs.

    A subject or a field may itself contain an article and connectors. The
    first occurrence need not be the boundary between the two.
    """
    core = _core(query)
    if len(core) > 250:
        return ()
    choices = []
    for marker in _CONNECTOR.finditer(core):
        left, right = core[:marker.start()], core[marker.end():]
        if left and right:
            choices.append((right, left.removeprefix("the ")) if marker[0] in (" of ", " for ") else (left, right))
        if len(choices) > 8:
            return ()
    return tuple(choices)


def _requested(query, subject, label, choices=None):
    """Preserve modifiers, name order and suffixes."""
    subject = subject.replace("’", "'")
    label = label.replace("’", "'")
    if choices is None:
        choices = targets(query)
    if choices:
        return (subject, label) in choices
    core = _core(query)
    return not _CONNECTOR.search(core) and core == f"{subject} {label}"


def observed_fields(session, job_id, evidence):
    """Check field ownership against the task's stored observation, once per result.

    A positive step ID or a title in the result alone cannot establish that
    the step belonged to this task and contained this field.
    """
    from ...agent.review_protocol import provenance

    steps = defaultdict(list)
    for source in evidence.values():
        step = source.get("step_id")
        quote = source.get("quote")
        if type(step) is int and 0 < step <= 2**31 - 1 and isinstance(quote, str) and _FIELD.fullmatch(quote):
            steps[step].append(source)
    confirmed = set()
    if not steps or len(steps) > 200:
        return confirmed
    obs = AgentStep.observation
    result = AgentStep.outcome
    rows = session.execute(select(
        AgentStep.id, obs["url"], obs["title"], obs["http_status"], obs["research_chunks"],
        result["after_url"], result["evidence_observation"],
    ).where(AgentStep.job_id == job_id, AgentStep.status == "succeeded",
            AgentStep.id.in_(steps)).execution_options(yield_per=8))
    for step, url, title, status, chunks, destination, after in rows:
        # Navigating stores the destination on the action that reached it.
        # A subsequent step can observe a changed page. Never join across
        # steps or combine the title of one document with another's chunks.
        origins = [(url, title, status, chunks)]
        if isinstance(after, dict) and isinstance(destination, str) and destination and after.get("url") == destination:
            origins.append((destination, after.get("title"), after.get("http_status"), after.get("research_chunks")))
        for address, heading, code, excerpts in origins:
            if not usable_document(code) or not isinstance(excerpts, list) or len(excerpts) > 200:
                continue
            fragments = [provenance({**chunk, "step_id": step, "url": address, "source_title": heading,
                                     "extraction_method": chunk.get("method", "rendered_dom")})
                         for chunk in excerpts if isinstance(chunk, dict)]
            confirmed.update(s["id"] for s in steps[step] if provenance(s) in fragments)
    return confirmed


def _subject(source):
    if (source.get("row", False) is not False or source.get("extraction_method") != "rendered_dom"
            or source.get("verification_status") != "verified"
            or type(source.get("step_id")) is not int or source["step_id"] < 1):
        return ""
    heading = _words(source.get("heading"))
    # The observer supplies record_subject only for the first description
    # in its enclosing card. For an ordinary page require both a matching
    # heading and title. A retained heading from a past card is insufficient.
    owner = source.get("record_subject", source.get("source_title"))
    if not heading or len(heading) > 160 or heading != _words(owner):
        return ""
    return heading


def _field_source(source):
    # Public table excerpts are JSON objects. The separator between keys
    # and values does not make a citation a standalone label/value line.
    if source.get("kind") == "structured" and source.get("source_id") and "step_id" not in source:
        return False
    quote = source.get("quote")
    return bool(source.get("row") or isinstance(quote, str) and _FIELD.fullmatch(quote))


def attribute(content, sources, objective, observed):
    """Return graph fields, an empty mapping for prose, or abstain on ambiguity."""
    field = _FIELD.fullmatch(content)
    if not field and not any(_field_source(s) for s in sources):
        return {}
    if not field or not sources or any(s["id"] not in observed or s.get("quote") != content for s in sources):
        return None
    subjects = {_subject(s) for s in sources}
    if len(subjects) != 1:
        return None
    subject, label, value = subjects.pop(), _words(field[1]), field[2]
    if (not subject or not label or len(label) > 80 or len(value) > 400 or private_text(subject)
            or private_text(content) or credential_name(label.replace(" ", "_"))
            or not _requested(objective, subject, label)):
        return None
    return {"subject": subject, "predicate": label, "object": value}


def relevant(row, query, choices=None):
    """Exclude detached or mismatched literals, including pre-upgrade backups."""
    if row["kind"] != "research" or row["category"] != "semantic":
        return True
    field = _FIELD.fullmatch(row["content"].removeprefix(UNDATED))
    if not field:
        return True
    subject = row.get("subject")
    label = _words(field[1])
    return bool(isinstance(subject, str) and subject and label and row.get("predicate") == label
                and row.get("object") == field[2] and _requested(query, subject, label, choices))
