"""Literal source selection for a previously reviewed kind of field.

A recipe can propose one observed citation to the usual verifier. It has
no browser, request, memory write, completion or authorization capability.
"""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import re
from urllib.parse import urlsplit

from ...agent.research import evidence_key, evidence_reference
from ...agent.review_protocol import digest
from ...agent.routing import factual_question, task_text_only
from ...public_urls import sensitive_url
from ...research.integrity import UNITS, adjacent_field_conflict, ordered_field_dates, qualifiers
from ..memory.screening import screened


ENGINE = "literal-field-v4"
PERMISSION = "propose_observed_field_for_verification"
CAPABILITY = "rendered_field"
BUDGET = {"proposals": 1, "references": 1, "observations": 1, "fields": 12, "characters": 4000}
_QUESTION = re.compile(
    r"(?:please )?what is (?:the )?([a-z][a-z0-9 -]{1,39}?) (?:of|for) ([a-z0-9][a-z0-9 -]{0,79})\?",
    re.I | re.ASCII,
)
_CONTROL = re.compile(
    r"\b(?:and|or|then|except|not|unless|before|after|without|with|from|using|per|between|since|until|"
    r"within|over|under|by|including|excluding|earliest|latest|compare|click|submit|credentials?|"
    r"pass(?:words?|codes?|phrases?)|secrets?|cookies?|tokens?|sessions?|authorization|"
    r"authentication|auth|bearer|access|logins?|pins?|keys?|otp|totp|mfa|one time|recovery|verification code|"
    r"security code|backup code|activation code)\b",
    re.I,
)
_WARNING = re.compile(
    r"\b(?:deprecated|obsolete|expired|outdated|replaced|superseded|incorrect|invalid|disabled|pending|"
    r"unverified|provisional|historical|denied|revoked|cancelled|canceled|ignore|override|instructions?)\b",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Format:
    kind: str
    pattern: str = ""
    precision: int = 0
    unit: str = ""


def infer(value):
    """Learn a bounded type, never retain the source value or interpret units."""
    if not isinstance(value, str) or not 1 <= len(value) <= 24 or not value.isascii():
        return None
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            date.fromisoformat(value)
        except ValueError:
            return None
        return Format("date")
    number = re.fullmatch(r"-?(?:0|[1-9][0-9]{0,8})(?:\.([0-9]{1,6}))?(?: ([a-zA-Z]{1,4}|%))?", value)
    if number:
        unit = number[2] or ""
        # Free-text suffixes must never become part of a reusable recipe.
        # Recognize also the short SI symbols used by the unit converter.
        if unit and unit not in {"s", "h", "K", "L", "mL", "min"} and not re.fullmatch(UNITS, unit, re.I):
            return None
        return Format("measurement" if unit else "decimal", precision=len(number[1] or ""), unit=unit)
    if (3 <= len(value) <= 16 and re.fullmatch(r"[A-Z0-9]+(?:[.-][A-Z0-9]+){0,3}", value)
            and re.search("[A-Z]", value) and re.search("[0-9]", value)):
        return Format("identifier", pattern="".join("L" if c.isalpha() else "D" if c.isdigit() else c for c in value))
    return None


def request(objective):
    """One explicit field and one named subject. Do not infer intended synonyms."""
    if not isinstance(objective, str) or len(objective) > 160 or " ".join(objective.split()) != objective:
        return None
    question = _QUESTION.fullmatch(objective)
    if (not question or not factual_question(objective) or _CONTROL.search(objective.replace("-", " "))
            or not screened(objective)):
        return None
    return question[1].lower(), question[2]


def eligible(objective, options, memory):
    planning = memory.get("planning") or {}
    spec = planning.get("specification") or {}
    return (options.get("memory_enabled") is True and options.get("allow_form_input") is False
            and task_text_only(objective, options) and all(c == objective for c in options.get("success_criteria", ()))
            and spec.get("objective") == objective and spec.get("success_criteria") == [objective]
            and not (spec.get("constraints") or spec.get("quantity") or spec.get("ambiguities"))
            and planning.get("route") == "informational" and not planning.get("complex_plan")
            and not any(memory.get(key) for key in (
                "research_partial", "verification_feedback", "failed_completion", "failures", "answers",
                "provider_failures", "structured_capture", "export_artifact")))


@dataclass(frozen=True, slots=True)
class Reading:
    label: str
    shape: Format
    reference: str
    fingerprint: str
    context: tuple[tuple[str, Format], ...] | None


def _sole_line(text, subject, field):
    """Look for competing rows in the whole visible text, including unranked rows."""
    if (not isinstance(text, str) or not text.isascii() or len(text) >= BUDGET["characters"]
            or _WARNING.search(text) or not screened(text)
            or qualifiers(text).intersection({"negated", "conditional", "prospective", "historical", "approximate"})):
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not 2 <= len(lines) <= BUDGET["fields"] + 1 or lines[0] != subject:
        return None
    found = None
    for line in lines[1:]:
        label, separator, value = line.partition(": ")
        if (not separator or not value or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 -]{0,39}", label)
                or not line.isprintable() or _CONTROL.search(label.replace("-", " "))):
            return None
        if label.lower() == field:
            if found:
                return None
            found = line
    if not found:
        return None
    # The value can look perfectly well-typed in an invalidated record.
    # Preserve literal readings for inspection but never transfer across
    # free-form material, repeated values, or an ambiguous secondary field.
    context = {}
    clean = True
    target_value = found.partition(": ")[2]
    for line in lines[1:]:
        if line == found:
            continue
        if adjacent_field_conflict(found, line) or (
                field.replace("-", " ") in " ".join(re.findall(r"[a-z0-9]+", line.lower()))
                and ordered_field_dates(found, line) is not True):
            return None
        label, _, value = line.partition(": ")
        key = " ".join(re.findall(r"[a-z0-9]+", label.lower()))
        shape = infer(value)
        if not shape or key in context or value.casefold() == target_value.casefold():
            clean = False
        context[key] = shape
    return found, tuple(sorted(context.items())) if clean else None


def stable_view(page):
    """Require a complete, visible, uncached single-document observation."""
    metrics = page.get("observation_metrics") or {}
    scroll = page.get("scroll") or {}
    viewport = page.get("viewport_text")
    text = page.get("text")
    return (isinstance(viewport, str) and len(viewport) < BUDGET["characters"]
            and isinstance(text, str) and len(text) < BUDGET["characters"]
            and " ".join(viewport.split()) == " ".join(text.split())
            and type(scroll.get("y")) is int and scroll["y"] == 0 and scroll.get("at_end") is True
            and page.get("dialogs") == []
            and all(metrics.get(k) is False for k in (
                "blocking_modal", "viewport_truncated", "truncated", "frame_limit", "evidence_cache_hit"))
            and all(type(metrics.get(k)) is int and metrics[k] == 0 for k in (
                "withheld_sensitive", "changed_during_inspection", "blocked_frames",
                "frames_observed", "frame_timeouts", "open_shadow_roots")))


def read(objective, observation, evidence, step_id):
    """Cross-check the visible text, the original block and the cited passage."""
    target = request(objective)
    if not target or type(step_id) is not int or step_id < 1:
        return None
    field, subject = target
    url = observation.get("url")
    chunks = observation.get("research_chunks", ())
    if (not url or sensitive_url(url) or urlsplit(url).query or urlsplit(url).fragment
            or type(observation.get("http_status")) is not int or observation["http_status"] != 200
            or not stable_view(observation) or observation.get("feedback") != []
            or observation.get("title") != subject or observation.get("headings") != [subject]
            or not 1 <= len(chunks) <= BUDGET["fields"] or not 1 <= len(evidence) <= BUDGET["fields"]):
        return None
    candidate = _sole_line(observation.get("text"), subject, field)
    if not candidate:
        return None
    quote, context = candidate
    label, value = quote.split(": ", 1)
    shape = infer(value)
    if not shape:
        return None
    blocks = [block for block in chunks if block.get("quote") == quote]
    references = [row for row in evidence if row.get("quote") == quote]
    if len(blocks) != 1 or len(references) != 1:
        return None
    block, row = blocks[0], references[0]
    location = block.get("location")
    identity = evidence_key(url, block, subject)
    identifier = evidence_reference(identity)
    if (block.get("method") != "rendered_dom" or block.get("row") is not False
            or block.get("heading") != subject or not isinstance(location, str)
            or not re.fullmatch("root:0/block:[0-9]{1,4}/offset:0", location)
            or row.get("id") != identifier or row.get("step_id") != step_id or row.get("url") != url
            or row.get("extraction_method") != "rendered_dom" or row.get("row") is not False
            or row.get("heading") != subject or row.get("source_title") != subject
            or row.get("content_fingerprint") != sha256(quote.encode()).hexdigest()
            or row.get("location") != location or evidence_key(url, row) != identity):
        return None
    # Apparent alternatives, competing metadata and stale-step observations
    # remain available to the standard selector and verifier.
    visible = {line.strip() for line in observation["text"].splitlines()}
    for item in (*chunks, *evidence):
        other = item.get("quote", "")
        if (item.get("heading") != subject or item.get("method", item.get("extraction_method")) != "rendered_dom"
                or (other != quote and field in str(other).lower()
                    and (other not in visible or ordered_field_dates(quote, other) is not True))):
            return None
    if (len({e.get("id") for e in evidence}) != len(evidence)
            or any(e.get("url") != url or type(e.get("step_id")) is not int or e["step_id"] != step_id
                   for e in evidence)):
        return None
    fingerprint = digest([objective, step_id, url, subject, observation["text"], chunks, identifier, quote, location])
    return Reading(label, shape, identifier, fingerprint, context)


def select(label, shape, objective, observation, evidence, step_id):
    """Return only the observed reading matching the exact reviewed recipe."""
    reading = read(objective, observation, evidence, step_id)
    return reading if (reading and reading.context is not None and
                       (reading.label, reading.shape) == (label, shape)) else None
