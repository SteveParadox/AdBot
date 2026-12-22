"""Necessary ownership and modality checks for a named event in a cited statement."""
import re

from .field_values import time_marker
from .integrity import event_precision
from .periods import observation_window
from .ranking import TOKEN
from .requirements import normalized, ordered_subject, terms


# Only grammatical links may separate a named owner and its predicate.
# A location, department, possessive object or extra actor changes the binding.
_LINK = re.compile(
    r"(?: (?:is|are|was|were|will|be|been|has|have|had|currently|normally|usually|"
    r"officially|originally|first|last|also|still|now|finally|permanently)){1,4}$"
)
_UNCERTAIN = re.compile(
    r"\b(?:unless|pending|might|could|would|possibly|potentially|probably|likely|perhaps|"
    r"subject to|proposed|expected|anticipated|estimated|tentative(?:ly)?|plans? to|planned to|hopes? to|"
    r"used to|formerly|previously|if)\b"
)
_ATTRIBUTE = re.compile(r"^(?:dates?|days?|times?|months?|years?)\b *")
_PREPOSED = re.compile(r"^(?:of|for|at) (.+?) (?:is|are|was|were) (.+)$")
_TIME_LINK = re.compile(
    r"(?:(?:is|are|was|were) )?"
    r"(?:(?:in|at|from) (?:[\w'-]+ ){1,4}(?=(?:on|at|in) ))?"
    r"(?:(?:normally|usually|officially|first|last|exactly) )?"
    r"(?:(?:in|at|on|from|until|since|by|during|every|each|of) )?"
)
_CONDITION = re.compile(r"\b(?:once|upon|after|before|during|whenever|when|until)\b")


def _owner(phrase, facet):
    if not phrase:
        return False
    # References inherited from a previous criterion may have no literal
    # spelling. In that case still require the whole nominal, not a subset.
    if facet.subject_order:
        return ordered_subject(phrase) == facet.subject_order
    return terms(phrase) == facet.subject


def _attached(value):
    """The first calendar expression must belong to this predicate."""
    # A bare year can be a value after a colon. Treat the start of the
    # isolated value as the field boundary, without altering the quote.
    tail = ": " + value
    marker = time_marker(tail)
    if not marker:
        return False
    # A named date can put its day before the first month marker.
    start = marker.start()
    if marker[0].isalpha() and event_precision(marker[0], "month"):
        if day := re.search(r"\b\d{1,2} $", tail[:start]):
            start = day.start()
    return bool(_TIME_LINK.fullmatch(tail[2:start]))


def _asserted(text, facet):
    if _UNCERTAIN.search(text):
        return False
    if facet.auxiliary in {"did", "was", "were"} and "scheduled" in text.split():
        return False
    return event_precision(text, facet.kind)


def _field(owner, label, value, facet):
    # Only short calendar values may borrow the owner of a heading. A
    # sentence inside the value could assert an event about someone else.
    if not _owner(owner, facet) or terms(_ATTRIBUTE.sub("", label)) - terms(facet.kind) != facet.predicate:
        return False
    return _attached(value) and _asserted(value, facet)


def _event(clause, facet, shared):
    # Strip only a validated fronted calendar adjunct, not a year inside
    # the name or a trailing date that supplies the actual answer.
    window, rest = observation_window(clause)
    fronted = bool(window and clause.endswith(rest))
    if fronted:
        clause = rest
    for match in TOKEN.finditer(clause):
        if terms(match[0]) != facet.predicate:
            continue
        left = clause[:match.start()].strip()
        right = _ATTRIBUTE.sub("", clause[match.end():].strip(" :=,"))
        if left in {"", "the"} and (inverted := _PREPOSED.fullmatch(right)):
            if _owner(inverted[1], facet):
                return _attached(inverted[2])
        if (not left and shared) or _owner(_LINK.sub("", left).removesuffix("'s"), facet):
            return fronted or _attached(right) or (facet.conditional and _CONDITION.match(right))
    return False


def event_bound(part, facet):
    """Check both proposals and sources, including corroborating citations."""
    if not facet.subject or len(facet.predicate) != 1:
        return not part.tentative
    if len(part.text) > 1200:
        return False
    if part.field:
        field = part.field
        return _field(field.owner or field.label, normalized(field.label if field.owner else field.header),
                      normalized(field.value), facet)
    text = normalized(part.text).replace("’", "'").strip(" .!;")
    if part.field_owner and part.field_label and not facet.subject <= part.field_label:
        label, _, value = text.partition(":")
        return _field(" ".join(part.field_owner), label, value.strip(), facet)

    # A shared event must start directly with its verb. A later clause
    # naming another actor cannot inherit the first owner's time or name.
    clauses = text.split(" and ", 5)
    if len(clauses) > 5:
        return False
    shared = False
    for clause in clauses:
        if _event(clause, facet, shared) and _asserted(clause, facet):
            return True
        shared = False
        if facet.subject_order:
            words = ordered_subject(clause)
            n = len(facet.subject_order)
            shared = (words[:n] == facet.subject_order and len(words) > n and words[n].endswith(("s", "ed"))
                      and _attached(" ".join(words[n + 1:])) and not _UNCERTAIN.search(clause))
    return False
