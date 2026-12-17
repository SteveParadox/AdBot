"""Bounded interpretation of listing requirements, independent of model proposals."""

import operator
import re
from dataclasses import dataclass

from .routing import exhaustive_request, inventory_lead, inventory_subject, literal_category, literal_tag, requested_operation, words


_FIELDS = re.compile(r"\b(?:with|including|include|showing|returning)\s+(.+)", re.I)
_RETURN = re.compile(r"(?:return|include|show|provide|report|display|output)\s+(.+)", re.I)
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})"
_PREFIX = re.compile(
    r"\b(?:(?P<kind>at least|at most|up to|exactly|the first|first|no more than|no fewer than) "
    rf"|between (?P<minimum>{_NUMBER}) and )?(?P<limit>{_NUMBER}) (?=\w)", re.I,
)
COMPARISONS = {
    "under": operator.lt, "below": operator.lt, "less than": operator.lt, "before": operator.lt,
    "over": operator.gt, "above": operator.gt, "more than": operator.gt, "after": operator.gt,
    "at most": operator.le, "up to": operator.le, "at least": operator.ge, "priced at": operator.eq,
    "from": operator.eq,
}
_FILTER = re.compile(
    r"\b(?:(?:that|which) (?:is|are) )?(?:(?:priced|costing) )?"
    r"(except|excluding|without|in|within|near|where|whose|located in|based in|between|"
    + "|".join(COMPARISONS) + r")\s+(.+)", re.I,
)
_CRITERION_PREFIX = re.compile(r"^(?:only )?(?:include|show|return|list|find|collect|provide)(?: only)?\s+", re.I)
_REFERENCE = re.compile(r"(?:entries|records|rows|items)(?: for (.+))?", re.I)
_UNSUPPORTED = ("unsupported", "")


@dataclass(frozen=True)
class InventoryRequest:
    subject: str | None = None
    fields: tuple[str, ...] = ()
    conditions: tuple[tuple[str, str], ...] = ()
    counts: tuple[tuple[str, int, int | None], ...] = ()
    source: str = ""
    include_identity: bool = False

    @property
    def supported(self):
        return _UNSUPPORTED not in self.conditions

    @property
    def literal(self):
        if tag := literal_tag(self.subject or ""):
            return "observed_tags", tag
        if category := literal_category(self.subject or ""):
            return "observed_labels", category
        return None


def _counted_subject(text):
    """Separate a leading record count from price and date predicates."""
    count = _PREFIX.search(text)
    if not count or inventory_subject(text[:count.start()] + "entries") != "semantic:entries":
        return text, None
    value = int(count["limit"].replace(",", ""))
    minimum = int(count["minimum"].replace(",", "")) if count["minimum"] else None
    return text[:count.start()] + text[count.end():], ((count["kind"] or "").casefold(), value, minimum)


def _fields(text):
    return [re.sub(r"^(?:a|an|the|their)\s+", "", field.strip(), flags=re.I)
            for field in re.split(r",|\band\b", text, flags=re.I) if field.strip()]


def _condition(match):
    kind, target = match[1].casefold(), match[2].strip(" ,")
    return kind, target if kind in COMPARISONS else " ".join(words(target))


def _sentences(text):
    return [phrase.strip().rstrip(".?!;") for phrase in re.split(r"(?<=[.?!;])\s+|\n+", text.strip())
            if phrase.strip().rstrip(".?!;")]


def inventory_request(objective, criteria=()):
    """Recognize a full listing contract or decline it.

    An unparsed subject is never permission to return an unfiltered table.
    Independent criteria must constrain the same subject. Only explicit
    fields, quantified objectives and supported predicates can be added.
    """
    if isinstance(objective, InventoryRequest):
        return objective
    sentences = _sentences(objective)
    if not sentences:
        return InventoryRequest(conditions=(_UNSUPPORTED,))
    main, count = _counted_subject(" ".join(sentences[0].split()))
    projection = _FIELDS.search(main)
    base = main[:projection.start()] if projection else main
    requested = projection[1] if projection else ""
    before = None if inventory_subject(base) == "table rows" else _FILTER.search(base)
    after = _FILTER.search(requested)
    if before:
        base = base[:before.start()]
    subject = inventory_subject(base.rstrip(" ,"), coordinated=True)
    if not (exhaustive_request(objective) or requested_operation(objective) == "enumeration" or inventory_lead(main)):
        return InventoryRequest()
    if after:
        requested = requested[:after.start()]
    fields = _fields(requested)
    include_identity = bool(projection)
    conditions = [_condition(match) for match in (before, after) if match]
    if not subject:
        # Retain any independently stated field/count requirements. A general
        # route for a compound subject cannot disable those requirements.
        conditions.append(_UNSUPPORTED)
    counts = [count] if count else []
    literal = " ".join(objective.casefold().split()).rstrip(".?!")
    extra = [part for criterion in criteria if " ".join(criterion.casefold().split()).rstrip(".?!") != literal
             for part in _sentences(criterion)]
    for clause in dict.fromkeys([*sentences[1:], *extra]):
        text, amount = _counted_subject(" ".join(clause.split()))
        if amount:
            counts.append(amount)
            if inventory_subject(text) != subject:
                conditions.append(_UNSUPPORTED)
            continue
        if exhaustive_request(text) and not exhaustive_request(objective):
            conditions.append(_UNSUPPORTED)
            continue
        predicate = _FILTER.search(text)
        returns = _RETURN.fullmatch(text)
        if predicate:
            head = _CRITERION_PREFIX.sub("", text[:predicate.start()]).strip().casefold()
            reference = _REFERENCE.fullmatch(head)
            if head and not (reference and not reference[1]) and inventory_subject("List " + head) != subject:
                conditions.append(_UNSUPPORTED)
                continue
            conditions.append(_condition(predicate))
        elif returns:
            fields.extend(_fields(returns[1]))
            include_identity |= text.casefold().startswith("include ")
        elif inventory_subject(text) != subject:
            conditions.append(_UNSUPPORTED)
    # Generic rows with a named source are a structural extraction. Bind that
    # source independently of any model-selected column aliases.
    reference = _REFERENCE.fullmatch((subject or "").removeprefix("semantic:"))
    source = ""
    if reference and (fields or conditions):
        subject, source = "", reference[1] or ""
    return InventoryRequest(subject, tuple(dict.fromkeys(fields)), tuple(dict.fromkeys(conditions)),
                            tuple(dict.fromkeys(counts)), source, include_identity)
