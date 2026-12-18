"""Small, exact comparisons shared by website and web research verification."""

from fractions import Fraction
import re

from .integrity import NUMBER, _RATE, numerical_support, qualifiers, quantities, rate_periods
from .measurement_frame import compatible, frame, name, subject
from .statements import statements


RELATION = re.compile(
    r"\b(more expensive|less expensive|more|higher|greater|costlier|less|lower|cheaper|fewer)\s+than\b", re.I
)
_HIGHER = {"more", "higher", "greater", "more expensive", "costlier"}
_PRICE = {"cheaper", "costlier", "more expensive", "less expensive"}


def _operand(quote):
    # Keep the full sentence, including conditions separated by commas.
    # A name in another sentence cannot establish attribution.
    pieces = [part for part in statements(quote) if NUMBER.search(part)]
    if len(pieces) != 1 or qualifiers(quote):
        return None
    part = pieces[0]
    amounts = list(NUMBER.finditer(part))
    values = quantities(part)
    if len(amounts) != 1 or len(values) != 1:
        return None
    unit, value = next(iter(values))
    if (not unit or unit.startswith("ambiguous_") or unit in {"version", "date"}
            or len(value.as_tuple().digits) > 128):
        return None
    if (periods := rate_periods(quote)) and periods != {unit.partition("/")[2]}:
        return None
    amount = amounts[0]
    identity = frame(part[:amount.start()], part[amount.end():], unit)
    if identity:
        return identity, unit, Fraction(value)


def relative_comparison(claim):
    """Distinguish two-sided relationships from thresholds on a single amount."""
    relation = RELATION.search(claim)
    if relation and not re.match(r"\s*[$£€₦+\d-]", claim[relation.end():]):
        return relation


def _request(claim, relation, unit=None, scope=""):
    left, right = claim[:relation.start()], claim[relation.end():].strip(" .!;")
    amounts = list(NUMBER.finditer(left))
    if len(amounts) > 1 or NUMBER.search(right) or RELATION.search(right):
        return None
    amount = amounts[0] if amounts else None
    requested = frame(left[:amount.start()] if amount else left, left[amount.end():] if amount else "", unit)
    if not requested or requested.scope:
        return None
    if relation[1].casefold() in _PRICE:
        if requested.attribute not in {"value", "price"}:
            return None
        requested = requested._replace(attribute="price")
    other = name(right)
    if scope:
        if not other.endswith(" " + scope):
            return None
        other = other[:-len(scope)].strip()
    if unit and (rate := _RATE.search(other)) and rate.end() == len(other):
        if rate_periods(other) != {unit.partition("/")[2]}:
            return None
        other = other[:rate.start()].strip()
    if other and other != requested.subject:
        return requested, other


def stated_order(text):
    """Index opposite directions without assuming that a delta is a source value."""
    if len(text) > 500 or "than" not in text.casefold() or not (relation := relative_comparison(text)):
        return None
    pair = _request(text, relation)
    if not pair or qualifiers(text):
        return None
    first, second = pair
    if first.attribute == "value":
        return None
    names = tuple(sorted((first.subject, second)))
    higher = relation[1].casefold() in _HIGHER
    return (first.attribute, first.past, names, tuple(sorted(rate_periods(text)))), higher == (names[0] == first.subject)


def comparison_number_supported(claim, quotes, subjects=()):
    """Check ordered comparisons and exact changes against attributable operands."""
    relation = relative_comparison(claim)
    if not relation:
        return numerical_support(claim, quotes)
    literal = " ".join(claim.split()).rstrip(".")
    if any(literal == " ".join(quote.split()).rstrip(".") for quote in quotes):
        return True
    if len(quotes) != 2 or qualifiers(claim) or re.search(r"(?<=[.!?;])\s+", claim):
        return False
    a, b = map(_operand, quotes)
    if not a or not b or a[1] != b[1] or a[0][1:] != b[0][1:]:
        return False
    unit = a[1]
    if (requested := rate_periods(claim)) and requested != {unit.partition("/")[2]}:
        return False
    pair = _request(claim, relation, unit, a[0].scope)
    if not pair or not compatible(pair[0], a[0], unit):
        return False
    names = tuple(name(item) for item in subjects)
    lhs, rhs = subject(pair[0].subject, names), subject(pair[1], names)
    if not lhs or not rhs or lhs == rhs:
        return False
    for (first, _, x), (second, _, y) in ((a, b), (b, a)):
        if subject(first.subject, names) != lhs or subject(second.subject, names) != rhs:
            continue
        change = x - y if relation[1].casefold() in _HIGHER else y - x
        left = claim[:relation.start()]
        expected = quantities(left)
        if len(expected) > 1 or bool(expected) != bool(NUMBER.search(left)):
            return False
        if not expected:
            return change > 0
        delta_unit, delta = next(iter(expected))
        if delta_unit == "%" and unit != "%":
            # A relative change uses the right-hand quantity as the base.
            return y > 0 and delta > 0 and 100 * change == Fraction(delta) * y
        if (delta_unit, unit) == ("pp", "%") or delta_unit == unit != "%":
            return delta > 0 and change == delta
    return False
