"""Bounded English syntax for named table conditions.

Parsing has no access to observations. A syntactic match still needs field,
literal, identity and permission checks in report_contract.
"""

from dataclasses import dataclass
import re

from .cardinality import COUNT_PATTERN, count_limits


_REQUEST = re.compile(
    r"(?:please )?(?:collect|find|list|identify|gather|locate|return|show|give|provide|compile) (?:me )?"
    r"(?:(?:a |the )?list of )?"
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
    if not match or match[1].startswith("0"):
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
VERIFY = re.compile(r"verify these conditions for each (.{1,80})", re.I)
CONTACT = re.compile(
    r"(?:identify|show|provide|include) (?:a|one) public(?:ly available)? (?:business |company )?"
    r"contact channel for each (.{1,80})", re.I,
)
_CONTINUATION = re.compile(
    r"(?:, (?:and )?| and )(?=(?:only include|require|verify these conditions|include|identify|show|return|provide|"
    r"cite|prepare|compose|write|create|draft|never send|do not send) )", re.I,
)


def clauses(text):
    """Keep field lists and 'for each …, show …' together across punctuation."""
    result = []
    for sentence in re.split(r"\. +|; *", " ".join(text.split()).removesuffix(".")):
        start = 0
        for boundary in _CONTINUATION.finditer(sentence):
            part = sentence[start:boundary.start()]
            if re.fullmatch(r"for each [^,]{1,80}", part, re.I):
                continue
            result.append(part)
            start = boundary.end()
        result.append(sentence[start:])
    return result


def after_verified_rows(spec):
    """Keep unconsumed questions separate from independently checked table obligations.

    Only called for a full reconstruction against the original objective.
    Do not change the spec used for source counts, policy or publication.
    """
    header = clauses(spec["objective"])[0]

    def remaining(text):
        parts = clauses(text)
        rest = [part for part in parts if part != header and not any(
            rule.fullmatch(part) for rule in (SOURCE, VERIFY, CONTACT, QUALIFICATION))]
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
WHOLE_DIGITS, FRACTION_DIGITS = 16, 10
DECIMAL = rf"-?(?:0|[1-9][0-9]{{0,{WHOLE_DIGITS - 1}}})(?:\.[0-9]{{1,{FRACTION_DIGITS}}})?"
ISO_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_VALUE = rf"(?:{ISO_DATE}|{DECIMAL})"
_OPERATORS = {
    "at least": ">=", "no less than": ">=", "no fewer than": ">=", "greater than": ">",
    "more than": ">", "above": ">", "over": ">",
    "at most": "<=", "no more than": "<=", "less than": "<", "fewer than": "<", "under": "<", "below": "<",
    "before": "is before", "on or before": "is on or before", "no later than": "is on or before",
    "after": "is after", "on or after": "is on or after", "no earlier than": "is on or after",
    "<": "<", "<=": "<=", ">": ">", ">=": ">=",
}
_BOUND = rf"(?:{'|'.join(_OPERATORS)}) {_VALUE}"
_BETWEEN = rf"between {_VALUE} and {_VALUE}"
_INTERVAL = rf"(?:{_BETWEEN} (?:inclusive|exclusive)|(?:from )?{_VALUE} (?:to|through) {_VALUE}|{_VALUE} *– *{_VALUE})"
_EXPRESSION = rf"(?:{_BOUND}(?: and {_BOUND})?|{_INTERVAL})"
# Operators use the English ASCII vocabulary. Field names and values can
# still contain Unicode. A lookalike keyword cannot change the comparison.
_ENGLISH = re.I | re.ASCII
_FIRST = re.compile(rf"(.{{1,80}}?) (?:(?:is|are|of|must be) )?({_EXPRESSION})", _ENGLISH)
_LAST = re.compile(rf"({_EXPRESSION}) (.{{1,80}})", _ENGLISH)
_SUFFIX = re.compile(rf"({_BETWEEN}) (.{{1,80}}) \((inclusive|exclusive)\)", _ENGLISH)
_ON_DATE = re.compile(rf"(.{{1,80}}?) (?:is )?on ({ISO_DATE})", _ENGLISH)
_EQUAL = re.compile(r"(.{1,80}?) (is not|is|equals|!=|=) (.{1,120})", _ENGLISH)
_PART = re.compile(rf"(\b{_BETWEEN}\b|{_BOUND} and {_BOUND}\b)|, (?:and )?| and ", _ENGLISH)
_SYMBOLS = {"≤": "<=", "≥": ">="}
_DATE_OPERATOR = {"<": "is before", ">": "is after", "<=": "is on or before", ">=": "is on or after"}


def _parts(text):
    text = re.sub(r" *(>=|<=|!=|[≥≤=<>]) *", lambda m: f" {_SYMBOLS.get(m[1], m[1])} ", text)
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
        elif suffix := _SUFFIX.fullmatch(part):
            field, expression = suffix[2], f"{suffix[1]} {suffix[3]}"
        elif on := _ON_DATE.fullmatch(part):
            yield on[1], "is", on[2]
            continue
        elif equal := _EQUAL.fullmatch(part):
            yield equal[1], equal[2].casefold(), equal[3]
            continue
        else:
            raise ValueError("Unbound table condition")
        if not re.fullmatch(_INTERVAL, expression, re.I):
            for item in re.split(" and ", expression, flags=re.I):
                comparison, value = item.rsplit(" ", 1)
                operator = _OPERATORS[comparison.casefold()]
                if comparison in _DATE_OPERATOR and re.fullmatch(ISO_DATE, value):
                    operator = _DATE_OPERATOR[comparison]
                yield field, operator, value
            continue
        low, high = re.findall(_VALUE, expression)
        temporal = bool(re.fullmatch(ISO_DATE, low))
        if temporal != bool(re.fullmatch(ISO_DATE, high)):
            raise ValueError("Range endpoints must have the same type")
        exclusive = expression.casefold().endswith(" exclusive")
        if temporal:
            operators = ("is after", "is before") if exclusive else ("is on or after", "is on or before")
        else:
            operators = (">", "<") if exclusive else (">=", "<=")
        yield field, operators[0], low
        yield field, operators[1], high
