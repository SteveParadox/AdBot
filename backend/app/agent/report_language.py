"""Bounded English syntax for named table conditions.

Parsing has no access to observations. A syntactic match still needs field,
literal, identity and permission checks in report_contract.
"""

from dataclasses import dataclass
import re

from .cardinality import COUNT_PATTERN, count_limits


_REQUEST = re.compile(
    r"(?:please )?(?:collect|find|list|identify|gather|locate|return|show|give|provide) (?:me )?"
    rf"(?:(?:exactly|at least) )?({COUNT_PATTERN}) (?:distinct |unique )?(?:(eligible|qualifying) )?(.+)", re.I,
)
_MULTIPLE = re.compile(
    r" (?:across|from) (?:multiple|(?:at least )?(?:2|two)|different|distinct|separate) (pages|sources)$", re.I,
)


@dataclass(frozen=True)
class Headline:
    count: int
    subject: str
    needs_filter: bool
    location: str | None
    multiple: str | None
    conditions: str | None
    inventory: str


def headline(text):
    match = _REQUEST.fullmatch(text)
    if not match:
        return None
    count, _, unresolved = count_limits(match[1])
    if unresolved or not 1 <= count <= 250:
        return None
    scope, *conditions = re.split(r" (?:where|with|whose) ", match[3], maxsplit=1, flags=re.I)
    inventory = text[:match.start(3) + len(scope)]
    subject, *location = re.split(" in ", scope, maxsplit=1, flags=re.I)
    multiple = _MULTIPLE.search(subject)
    if multiple:
        subject = subject[:multiple.start()]
    elif location and (multiple := _MULTIPLE.search(location[0])):
        location[0] = location[0][:multiple.start()]
    if multiple and count < 2:
        return None
    return Headline(count, subject, bool(match[2]), location[0] if location else None,
                    multiple[1].casefold() if multiple else None, conditions[0] if conditions else None, inventory)


PROJECTION = re.compile(
    r"(?:for each (.{1,80}?), )?"
    r"(?:(?:prepare|produce|create|return|provide) (?:a )?(?:structured )?report (?:with|showing|containing) |"
    r"(?:include|show|return|provide) )(?:(?:fields|columns): )?(.+)", re.I,
)
QUALIFICATION = re.compile(
    r"(?:only include (.{1,80}?) (?:where|with|whose)|require(?: that)?) (.+)", re.I,
)
SOURCE = re.compile(
    r"(?:cite (?:the |a )?source|(?:include|provide|show) (?:the |a )?source (?:url|link)) for each (.{1,80})",
    re.I,
)


def clauses(text):
    return re.split(r"\. +|; *", " ".join(text.split()).removesuffix("."))


def after_row_citations(spec):
    """For the question checker only, after row-level citations have been proved."""
    def remaining(text):
        parts = clauses(text)
        rest = [part for part in parts if not SOURCE.fullmatch(part)]
        return text if len(rest) == len(parts) else ". ".join(rest)

    return {**spec, "objective": remaining(spec["objective"]),
            "success_criteria": [remaining(text) for text in spec["success_criteria"]]}


_DRAFT_STYLE = r"(?:an? )?(?:personalized |personalised )?"
DRAFT = re.compile(
    rf"(?:(?:prepare|write|create|compose) {_DRAFT_STYLE}(?:outreach |e-?mail )?drafts?|"
    rf"draft {_DRAFT_STYLE}(?:outreach )?(?:e-?mails?|messages?))"
    r"(?: for each (.{1,80}?))?(?: (?:about|regarding|based on) (.{1,80}))?", re.I,
)


# Match an entire scalar condition before considering a literal label. Bare
# 'between' doesn't say which endpoints qualify, so require a boundary word.
_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_VALUE = rf"(?:{_DATE}|-?[0-9]{{1,16}}(?:\.[0-9]{{1,10}})?)"
_OPERATORS = {
    "at least": ">=", "no less than": ">=", "no fewer than": ">=", "greater than": ">",
    "more than": ">", "above": ">", "over": ">",
    "at most": "<=", "no more than": "<=", "less than": "<", "fewer than": "<", "under": "<", "below": "<",
    "before": "is before", "on or before": "is on or before", "no later than": "is on or before",
    "after": "is after", "on or after": "is on or after", "no earlier than": "is on or after",
    "<": "<", "<=": "<=", ">": ">", ">=": ">=",
}
_BOUND = rf"(?:{'|'.join(_OPERATORS)}) {_VALUE}"
_INTERVAL = rf"(?:between {_VALUE} and {_VALUE} (?:inclusive|exclusive)|(?:from )?{_VALUE} (?:to|through) {_VALUE})"
_FIRST = re.compile(rf"(.{{1,80}}?) (?:(?:is|are|of|must be) )?({_BOUND}|{_INTERVAL})", re.I)
_LAST = re.compile(rf"({_BOUND}|{_INTERVAL}) (.{{1,80}})", re.I)
_EQUAL = re.compile(r"(.{1,80}?) (is not|is|equals|!=|=) (.{1,120})", re.I)
_PART = re.compile(rf"(\bbetween {_VALUE} and {_VALUE}\b)|, (?:and )?| and ", re.I)


def _parts(text):
    start = 0
    for token in _PART.finditer(text):
        if not token[1]:
            yield text[start:token.start()]
            start = token.end()
    yield text[start:]


def predicates(text):
    """Expand only complete, typed ranges into a pair of ordinary constraints."""
    for part in _parts(text):
        if first := _FIRST.fullmatch(part):
            field, expression = first.groups()
        elif last := _LAST.fullmatch(part):
            expression, field = last.groups()
        elif equal := _EQUAL.fullmatch(part):
            yield equal[1], equal[2].casefold(), equal[3]
            continue
        else:
            raise ValueError("Unbound table condition")
        if re.fullmatch(_BOUND, expression, re.I):
            comparison, value = expression.rsplit(" ", 1)
            yield field, _OPERATORS[comparison.casefold()], value
            continue
        low, high = re.findall(_VALUE, expression)
        temporal = bool(re.fullmatch(_DATE, low))
        if temporal != bool(re.fullmatch(_DATE, high)):
            raise ValueError("Range endpoints must have the same type")
        exclusive = expression.casefold().endswith(" exclusive")
        if temporal:
            operators = ("is after", "is before") if exclusive else ("is on or after", "is on or before")
        else:
            operators = (">", "<") if exclusive else (">=", "<=")
        yield field, operators[0], low
        yield field, operators[1], high
