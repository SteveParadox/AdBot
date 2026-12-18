"""Small, exact comparisons shared by website and web research verification."""

from fractions import Fraction
import re

from .integrity import MONEY, _measurements, numerical_support, qualifiers, quantities, rate_periods


RELATION = re.compile(
    r"\b(more expensive|less expensive|more|higher|greater|costlier|less|lower|cheaper|fewer)\s+than\b", re.I
)
_HIGHER = {"more", "higher", "greater", "more expensive", "costlier"}
_SKIP = {"the", "a", "an", "of", "is", "are", "was", "were", "it", "its", "price", "cost", "costs", "for", "in"}


def _words(text):
    return [word.casefold() for word in re.findall(r"[^\W_]+", text)
            if word.casefold() not in _SKIP or word == "A"]


def _operand(quote):
    # Bind a subject to the actual value-bearing clause. A name elsewhere
    # in the same paragraph cannot establish attribution.
    pieces = list(_measurements(quote))
    if len(pieces) != 1:
        return None
    part, values, _ = pieces[0]
    if len(values) != 1 or qualifiers(quote):
        return None
    unit, value = next(iter(values))
    if (not unit or unit.startswith("ambiguous_") or unit in {"version", "date"}
            or len(value.as_tuple().digits) > 128):
        return None
    if (periods := rate_periods(quote)) and periods != {unit.partition("/")[2]}:
        return None
    return set(_words(part)), unit, Fraction(value)


def relative_comparison(claim):
    """Distinguish two-sided relationships from thresholds on a single amount."""
    relation = RELATION.search(claim)
    if relation and not re.match(r"\s*[$£€₦+\d-]", claim[relation.end():]):
        return relation


def comparison_number_supported(claim, quotes, subjects=()):
    """Check ordered comparisons and exact changes against attributable operands."""
    relation = relative_comparison(claim)
    if not relation:
        return numerical_support(claim, quotes)
    literal = " ".join(claim.split()).rstrip(".")
    if any(literal == " ".join(quote.split()).rstrip(".") for quote in quotes):
        return True
    left, right = claim[:relation.start()], claim[relation.end():]
    expected = quantities(left)
    if (len(expected) > 1 or quantities(right) or len(quotes) != 2 or qualifiers(claim)
            or RELATION.search(right) or re.search(r"(?<=[.!?;])\s+", claim)):
        return False
    lhs, rhs = _words(left), _words(right)
    if subjects:
        names = set().union(*(_words(name) for name in subjects))
        lhs, rhs = set(lhs) & names, set(rhs) & names
    else:
        # Without explicit entities, require a common subject prefix.
        lhs, rhs = set(lhs[:1]), set(rhs[:1])
    a, b = map(_operand, quotes)
    if not a or not b or a[1] != b[1]:
        return False
    if (requested := rate_periods(claim)) and requested != {a[1].partition("/")[2]}:
        return False
    direction = relation[1].casefold()
    if (direction in {"cheaper", "costlier", "more expensive", "less expensive"}
            or re.search(r"\b(?:costs?|prices?)\b", left, re.I)) and a[1].split("/")[0] not in MONEY:
        return False
    for (first, unit, x), (second, _, y) in ((a, b), (b, a)):
        # A short label may omit a modifier present in the declared
        # subject, but it must still distinguish its side of the comparison.
        if (not (lhs - rhs) & (first - second) or not (rhs - lhs) & (second - first)
                or (lhs - rhs) & (second - first) or (rhs - lhs) & (first - second)):
            continue
        change = x - y if direction in _HIGHER else y - x
        if not expected:
            return change > 0
        delta_unit, delta = next(iter(expected))
        if delta_unit == "%" and unit != "%":
            # A relative change uses the right-hand quantity as the base.
            return y > 0 and delta > 0 and 100 * change == Fraction(delta) * y
        if (delta_unit, unit) == ("pp", "%") or delta_unit == unit != "%":
            return delta > 0 and change == delta
    return False
