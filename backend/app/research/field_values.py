"""Distinguish an answer from a mention in the same sentence."""
import re
from typing import NamedTuple

from .integrity import MONEY, NUMBER, PERIOD, _FREQUENCY, counted_labels, quantities
from .measurement_frame import POSSESSION, field_measurement, frame, numbered_amount
from .requirements import normalized, ordered_subject, terms


_MEASURE = re.compile(r"(?:\b(?:is|are|was|were|costs?|prices?|equals?|at|of|for|totals?)|[:=])\s*$", re.I)
_INDIRECT = re.compile(r"\b(?:exclud\w*|includ\w*|plus|additional|apart from|less than|more than|"
                       r"at least|at most|starting (?:at|from)|up to|approximately|around)\b", re.I)
_COUNT_LINK = re.compile(r"(?:\s+(?:is|was|are|were|total(?:s|ed)?|equals?|of))?\s*[:=]?\s*$", re.I)
_TIME = re.compile(
    r"\b(?:[12]\d{3}|[01]?\d:[0-5]\d|2[0-3]:[0-5]\d|\d{1,2}\s*[ap]\.?m\.?|"
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekdays?|weekends?|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?= \d)|(?<=in )may|jun(?:e)?|jul(?:y)?|"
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


# A date, weekday and clock can describe a single event. End that value
# before a new noun, predicate or modifier supplies unrelated precision.
_CALENDAR_TOKEN = re.compile(
    rf"{_TIME.pattern}|\d{{1,4}}|\b(?:at|on|in|from|until|to)\b|[ ,:/.-]+", re.I,
)


def calendar_value(text, start):
    end = start
    while end < len(text) and (token := _CALENDAR_TOKEN.match(text, end)):
        end = token.end()
    return text[start:end].strip(" ,.")


def time_marker(text):
    """A monetary value, dotted decimal or publication label is not an event date."""
    for marker in _TIME.finditer(text):
        token = marker.group()
        if token.isdecimal():
            prefix = text[:marker.start()]
            if not _CALENDAR.search(prefix):
                continue
        return marker
    return None


def event_time(text):
    return time_marker(text) is not None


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


_NOMINAL = re.compile(r"^(?:the )?(?P<label>(?:[\w-]+ ){1,4}?)of (?P<owner>.+) (?:is|was|equals?|totals?)$")
_POSSESSIVE = re.compile(r"^(?P<owner>.+)['’]s (?P<label>(?:[\w-]+ ){1,4})(?:is|was|equals?|totals?)$")
_DIRECT = re.compile(r"(?:(.+?) )?(?:costs|weighs|is(?: priced at)?) ", re.I)
_JOIN = re.compile(r"\s+and\s+", re.I)
_FREE = re.compile(r"(.+) is free[.!]?")
_PRICE_LABEL = re.compile(r"(?:(?:" + "|".join(_FREQUENCY) + r"|current) )?(?:cost|price)")


def measured_clauses(text):
    """Resolve a shared subject only for short, affirmative measurements.

    This view is local to coverage. Never rewrite a citation or use a
    qualifier from one clause to complete a different measurement.
    """
    if len(text) > 600 or " and " not in text.casefold() or not NUMBER.search(text):
        return (text,)
    pieces = _JOIN.split(text, maxsplit=3)
    if not 2 <= len(pieces) <= 3:
        return (text,)
    owner, result, seen, copula = "", [], set(), False
    for clause in pieces:
        # A following dimension can share both the actor and the verb,
        # but only after an explicit dimensional predicate.
        if copula and NUMBER.match(clause):
            clause = "is " + clause
        match = _DIRECT.match(clause)
        if not match or not (number := NUMBER.match(clause, match.end())):
            return (text,)
        amount = quantities(clause[match.end():])
        if len(amount) != 1:
            return (text,)
        if match[1]:
            owner = match[1]
        elif not owner:
            return (text,)
        prefix = "" if match[1] else owner + " "
        identity = frame(prefix + match[0], clause[number.end():], next(iter(amount))[0])
        if (not identity or identity.past or identity.scope or identity in seen
                or not (identity.attribute == "price" or identity.dimension)):
            return (text,)
        copula = bool(identity.dimension and match[0].casefold().endswith("is "))
        seen.add(identity)
        result.append(prefix + clause)
    return result


class Measurement(NamedTuple):
    owner: tuple[str, ...] = ()
    dimension: str = ""
    past: bool = False


def measured_field(owner, label, value):
    """Use the same dimension and unit rules as field/prose dispute checks."""
    amounts = quantities(value) if NUMBER.fullmatch(value) else ()
    if len(amounts) == 1 and (bound := field_measurement(" ".join(owner), label, next(iter(amounts)))):
        if "/" not in bound[1] and bound[0].dimension:
            return Measurement(owner, bound[0].dimension)
    return Measurement(owner)


def measurement(text, amounts, field_owner):
    """Recover the entire grammatical owner, including editions and modifiers.

    A heading can introduce a bare field. It must never replace a subject
    already stated in the value's own clause.
    """
    if not amounts and (free := _FREE.fullmatch(normalized(text))):
        return Measurement(ordered_subject(free[1]))
    typed = [u for u, _ in amounts if u]
    if len(typed) != 1:
        return Measurement()
    for number in NUMBER.finditer(text):
        if not (number["symbol"] or number["currency"] or number["unit"]):
            continue
        prefix = normalized(text[:number.start()])
        if len(prefix) > 240:
            break
        value = text[number.start():].rstrip(" .!")
        if prefix.endswith((":", "=")):
            label = prefix[:-1].strip()
            if field_owner and (" " not in label or _PRICE_LABEL.fullmatch(label)):
                return measured_field(field_owner, label, value)
            prefix = label + " is"
        identity = frame(prefix, text[number.end():], typed[0])
        # A physical rate can describe change, never a scalar dimension.
        dimension = (identity.physical or "") if identity and "/" not in typed[0] else ""
        for syntax in (_NOMINAL, POSSESSION, _POSSESSIVE):
            if match := syntax.fullmatch(prefix):
                label = match["label"].strip().removeprefix("measured ")
                if typed[0].partition("/")[0] in MONEY and not _PRICE_LABEL.fullmatch(label):
                    if identity and identity.attribute == "value":
                        return Measurement(ordered_subject(identity.subject))
                    return Measurement()
                owner = ordered_subject(identity.subject if syntax is POSSESSION and identity else match["owner"])
                if not identity or identity.attribute == "of":
                    return measured_field(owner, label, value)
                return Measurement(owner, dimension, identity.past)
        if identity and (dimension or identity.attribute in {"price", "value"}):
            return Measurement(ordered_subject(identity.subject), dimension, identity.past)
        break
    return Measurement()


def price_terms(predicate, observed):
    """An explicit interval needs an unambiguous bound observation."""
    requested = predicate & _FREQUENCY.keys()
    if len(observed) > 1 or requested and {_FREQUENCY[term] for term in requested} != observed:
        return None
    return predicate - requested


def priced(text, amounts, subject=(), owner=()):
    """Fail closed on ambiguous prices, unrelated fees and publication years."""
    if owner and len(amounts) > 1:
        # Ignore a model number only when the exact, already bound actor
        # accounts for every numeric prefix and one currency value remains.
        if numbered_amount(list(NUMBER.finditer(text)), " ".join(owner)):
            amounts = frozenset(pair for pair in amounts if pair[0])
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
