"""Distinguish an answer from a mention in the same sentence."""
import re

from .integrity import MONEY, NUMBER, PERIOD, counted_labels
from .measurement_frame import frame
from .requirements import terms


_MEASURE = re.compile(r"(?:\b(?:is|are|was|were|costs?|prices?|equals?|at|of|for|totals?)|[:=])\s*$", re.I)
_INDIRECT = re.compile(r"\b(?:exclud\w*|includ\w*|plus|additional|apart from|less than|more than|"
                       r"at least|at most|starting (?:at|from)|up to|approximately|around)\b", re.I)
_COUNT_LINK = re.compile(r"(?:\s+(?:is|was|are|were|total(?:s|ed)?|equals?|of))?\s*[:=]?\s*$", re.I)
_TIME = re.compile(
    r"\b(?:[12]\d{3}|[01]?\d:[0-5]\d|2[0-3]:[0-5]\d|\d{1,2}\s*[ap]\.?m\.?|"
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekdays?|weekends?|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?= \d)|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"tomorrow|today|yesterday|noon|midnight|daily|monthly|annually|weekly|"
    r"every (?:day|week|year|hour)|(?:next|this|last) (?:year|month|week))\b", re.I,
)
_CALENDAR = re.compile(r"(?:\b(?:in|on|during|by|since|from|until|after|before|of|was|is|year)|[:=,])\s*$", re.I)
RULE_NOUNS = terms("policy rule term condition restriction")
_RULE_EFFECT = re.compile(
    r"\b(?:(?:allows?|permits|forbids?|prohibits?|requires?|authori[sz]es?|must|cannot) (?=\w)"
    r"|(?:is|are|remains?|stays?) (?:not )?(?:allowed|permitted|forbidden|prohibited|required|"
    r"authori[sz]ed|limited to)\b)", re.I,
)
_ABILITY = re.compile(
    r"\b(?:is|are|remains?|stays?) (?:not |fully |partially |only ){0,3}([a-z]{4,})able\b", re.I,
)
_SOURCE_LABELS = terms("source supply")
_PASSIVE_SOURCE = re.compile(
    r"\b(?:is|are|was|were) (?:[a-z]+ly )?([a-z]{3,}ed) (?:by|from|using|via) (.+)", re.I,
)


def supplied_by(text, subject, predicate, context):
    """Bind a source attribute to an explicit supplier in the same assertion."""
    if not predicate & _SOURCE_LABELS or not (match := _PASSIVE_SOURCE.search(text)):
        return False
    # "Funding source" can be answered by "X is funded by Y". A
    # subsidiary, a reversed relationship or an omitted Y is insufficient.
    owner = terms(text[:match.start()])
    return (owner <= subject <= owner | context
            and terms(match[1]) == predicate - _SOURCE_LABELS
            and bool(terms(match[2]) - subject - predicate))


def stated_policy(text, subject, predicate, context):
    """Require an operative rule or an attributed capability, beyond a mention."""
    if not predicate - subject:
        return False
    if effect := _RULE_EFFECT.search(text):
        # The topic must govern the actual permission or restriction. A
        # reminder that people must read a policy does not state the rule.
        actor = terms(text[:effect.start()]) - RULE_NOUNS
        if predicate <= actor <= subject | predicate:
            return True
    # Restrict derivation to an attributed predicate so "renewal" and
    # "renewable" can correspond without conflating entity names.
    if match := _ABILITY.search(text):
        owner = terms(text[:match.start()])
        if owner <= subject <= owner | context:
            root = terms(match[1])
            return all(term in root or term.removesuffix("al") in root for term in predicate)
    return False


def event_time(text):
    """A monetary value, dotted decimal or publication label is not an event date."""
    for marker in _TIME.finditer(text):
        token = marker.group()
        if token.isdecimal():
            prefix = text[:marker.start()]
            if not _CALENDAR.search(prefix):
                continue
        return True
    return False


def answer_values(text, values):
    """Keep only measured amounts when a calendar period qualifies the observation."""
    periods = set(PERIOD.findall(text))
    return frozenset((unit, value) for unit, value in values
                     if not unit.startswith("ambiguous_") and unit not in {"date", "version"}
                     and (unit or str(value) not in periods))


def counted(text, amounts, predicate):
    """A count needs the requested noun next to its value or as a field label."""
    if not predicate or len(amounts) != 1 or _INDIRECT.search(text):
        return False
    unit, value = next(iter(amounts))
    if unit or value < 0 or value != value.to_integral_value():
        return False
    if predicate <= terms(" ".join(counted_labels(text))):
        return True
    for number in NUMBER.finditer(text):
        if PERIOD.fullmatch(number["value"]):
            continue
        individual = re.match(
            r"\s+\w+(?:\s+\w+)?\s+(?:in|with)\s+individual\s+(\w+)\b", text[number.end():], re.I)
        if individual and predicate <= terms(individual[1]):
            return True
        left = _COUNT_LINK.sub("", text[:number.start()])
        if predicate <= terms(left) and terms(left.split()[-1]) & predicate:
            return not re.match(r"\s+[^\W\d_]+", text[number.end():])
    return False


def priced(text, amounts, subject=()):
    """Fail closed on ambiguous prices, unrelated fees and publication years."""
    if len(amounts) != 1:
        return False
    unit, _ = next(iter(amounts))
    if unit.partition("/")[0] not in MONEY:
        return False
    for number in NUMBER.finditer(text):
        if not number["symbol"] and not number["currency"] and not number["unit"]:
            continue
        before, after = text[:number.start()], text[number.end():]
        if _INDIRECT.search(text):
            # A modifier inside a complete named subject is part of the name.
            # Any modifier attached to the price itself still blocks support.
            identity = frame(before, after, unit)
            if (not subject or not identity or identity.attribute != "price" or identity.scope
                    or terms(identity.subject) != subject
                    or _INDIRECT.findall(text.casefold()) != _INDIRECT.findall(identity.subject)):
                continue
        if not _MEASURE.search(before):
            continue
        if re.match(r"\s+[^\W\d_]+", after) and not re.match(
                r"\s+(?:in|from|for|at|on|as of|per|each|a|an|and|every|billed|monthly|annually)\b", after, re.I):
            continue
        return True
    return False
