"""Necessary ownership and modality checks for a named event in a cited statement."""
import re

from .field_values import calendar_value, time_marker
from .integrity import event_precision
from .periods import observation_window
from .ranking import TOKEN
from .requirements import normalized, ordered_subject, terms


PLACE_PHRASE = re.compile(r"(?i:\b(?:at|in|near|from|on|inside|within|outside|across)\s+(?:the\s+)?)"
                          r"([A-Z][^\W\d_]+(?:[- ][A-Z][^\W\d_]+){0,4}|"
                          r"(?i:(?:north|south|east|west)(?:east|west)?(?:ern)?\s+[^\W\d_]+))")

# Only grammatical links may separate a named owner and its predicate.
# A location, department, possessive object or extra actor changes the binding.
_LINK = re.compile(
    r"(?: (?:is|are|was|were|will|be|been|has|have|had|currently|normally|usually|"
    r"officially|originally|first|last|also|still|now|finally|permanently)){1,4}$"
)
_UNCERTAIN = re.compile(
    r"\b(?:unless|pending|might|could|would|possibly|potentially|probably|likely|perhaps|"
    r"subject to|proposed|expected|anticipated|estimated|tentative(?:ly)?|plans? to|planned to|hopes? to|"
    r"cancelled|canceled|postponed|provisional(?:ly)?|unconfirmed|approximate(?:ly)?|"
    r"used to|formerly|previously|if)\b"
)
_ATTRIBUTE = re.compile(r"^(?:dates?|days?|times?|months?|years?)\b *")
_PREPOSED = re.compile(r"^(?:of|for|at) (.+?) (?:is|are|was|were) (.+)$")
_TIME_LINK = re.compile(
    r"(?:(?:is|are|was|were) )?"
    r"(?:(?:normally|usually|officially|first|last|exactly) )?"
    r"(?:(?:in|at|on|from|until|since|by|during|every|each|of) )?"
)
_PLACE = re.compile(r"(?:in|at|from) (?:[\w'-]+ ){1,4}(?:on|at|in) ")
_MODAL = re.compile(r"(?<!in )(?<!\d )\bmay [a-z]")
_CONDITION = re.compile(r"\b(?:once|upon|after|before|during|whenever|when|until)\b")


def _owner(phrase, facet):
    if not phrase:
        return False
    # References inherited from a previous criterion may have no literal
    # spelling. In that case still require the whole nominal, not a subset.
    if facet.subject_order:
        return ordered_subject(phrase) == facet.subject_order
    return terms(phrase) == facet.subject


def _attached(value, kind="detail", *, location=False):
    """The first calendar expression must belong to this predicate."""
    # A bare year can be a value after a colon. Treat the start of the
    # isolated value as the field boundary, without altering the quote.
    tail = ": " + value
    marker = time_marker(tail)
    if not marker or _MODAL.search(value):
        return False
    # A named date can put its day before the first month marker.
    start = marker.start()
    if marker[0].isalpha() and event_precision(marker[0], "month"):
        if day := re.search(r"\b\d{1,2} $", tail[:start]):
            start = day.start()
    lead = tail[2:start]
    if not (_TIME_LINK.fullmatch(lead) or location and _PLACE.fullmatch(lead)):
        return False
    return event_precision(calendar_value(tail, start), kind)


def standalone_calendar(value, kind):
    """Only a complete bare calendar expression can inherit a record owner."""
    # A single displayed field can answer both when and where. Separate
    # only a recognized terminal place phrase, retaining the original
    # statement for the independent location and ownership checks.
    value = value.strip(" .")
    for match in PLACE_PHRASE.finditer(value):
        if match.end() == len(value) and not time_marker(match[1]):
            value = value[:match.start()]
            break
    value = normalized(value).strip(" .")
    return bool(value and calendar_value(value, 0) == value and _attached(value, kind))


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
    return standalone_calendar(value, facet.kind) and _asserted(value, facet)


# Preterites are relevant only to the event verb in a past question.
# Never rewrite an owner, noun, adjective or the cited text.
_PRETERITE = {
    "began": "begin", "broke": "break", "built": "build", "came": "come", "drew": "draw",
    "drove": "drive", "fell": "fall", "flew": "fly", "gave": "give", "grew": "grow",
    "held": "hold", "kept": "keep", "knew": "know", "led": "lead", "left": "leave",
    "lost": "lose", "made": "make", "met": "meet", "ran": "run", "rose": "rise",
    "sent": "send", "sold": "sell", "spoke": "speak", "stood": "stand", "took": "take",
    "went": "go", "won": "win", "wrote": "write",
}


def _predicate(phrase, facet):
    if terms(phrase) == facet.predicate:
        return True
    if facet.auxiliary != "did" or len(facet.predicate) != 1:
        return False
    base = _PRETERITE.get(phrase)
    if not base and len(phrase) > 4 and phrase.endswith("ed"):
        base = phrase[:-2]
    return bool(base and terms(base) == facet.predicate)


def _tense(facet, left, verb):
    # Do not accept a later forecast as historical evidence or an old
    # schedule for a present enquiry. Keep passives such as "is served".
    links = set(left.split())
    if facet.auxiliary in {"did", "was", "were"}:
        return "will" not in links
    if facet.auxiliary in {"will", "do", "does", "is", "are"}:
        if links & {"was", "were", "had"} or verb.endswith("ed") and not links:
            return False
    return True


def _event(clause, facet, shared, location):
    # Strip only a validated fronted calendar adjunct, not a year inside
    # the name or a trailing date that supplies the actual answer.
    window, rest = observation_window(clause)
    fronted = bool(window and clause.endswith(rest))
    if fronted:
        fronted = event_precision(clause[:-len(rest)], facet.kind)
        clause = rest
    words = list(TOKEN.finditer(clause))
    size = len(facet.predicate)
    for index in range(len(words) - size + 1):
        match = words[index]
        last = words[index + size - 1]
        if not _predicate(clause[match.start():last.end()], facet):
            continue
        left = clause[:match.start()].strip()
        right = _ATTRIBUTE.sub("", clause[last.end():].strip(" :=,"))
        if left in {"", "the"} and (inverted := _PREPOSED.fullmatch(right)):
            if _owner(inverted[1], facet):
                return _attached(inverted[2], facet.kind)
        actor = _LINK.sub("", left)
        if not ((not left and shared) or _owner(actor.removesuffix("'s"), facet)):
            continue
        links = left[len(actor):]
        if not _tense(facet, links, last[0]):
            continue
        # A fronted year can describe publication of a notice instead.
        # Without an attached value require a finite predicate here.
        if fronted and not _MODAL.search(right) and (links or last[0].endswith(("ed", "s")) or last[0] in _PRETERITE):
            return True
        if _attached(right, facet.kind, location=location) or (facet.conditional and _CONDITION.match(right)):
            return True
    return False


def event_bound(part, facet):
    """Check both proposals and sources, including corroborating citations."""
    if not facet.subject or not facet.predicate:
        return not part.tentative
    if len(part.text) > 1200 or len(facet.predicate) > 8:
        return False
    if part.field:
        field = part.field
        return _field(field.owner or field.label, normalized(field.label if field.owner else field.header),
                      field.value, facet)
    text = normalized(part.text).replace("’", "'").strip(" .!;")
    if part.field_owner and part.field_label and not facet.subject <= part.field_label:
        label, _, value = part.text.partition(":")
        return _field(" ".join(part.field_owner), normalized(label), value.strip(), facet)

    # A shared event must start directly with its verb. A later clause
    # naming another actor cannot inherit the first owner's time or name.
    clauses = text.split(" and ", 5)
    if len(clauses) > 5:
        return False
    shared = False
    for clause in clauses:
        if _event(clause, facet, shared, part.location) and _asserted(clause, facet):
            return True
        shared = False
        if facet.subject_order:
            words = ordered_subject(clause)
            n = len(facet.subject_order)
            shared = (words[:n] == facet.subject_order and len(words) > n and words[n].endswith(("s", "ed"))
                      and _attached(" ".join(words[n + 1:])) and not _UNCERTAIN.search(clause))
    return False
