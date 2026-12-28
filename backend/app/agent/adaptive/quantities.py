"""Expression-independent quantities and intervals. Never infer a unit from a nearby price."""

from calendar import month_name
from datetime import date
from decimal import Decimal, localcontext
import re

from .logic import Bound, Status

_CARDINAL = {
    name: str(i)
    for i, name in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
# This grammar maps mathematical operators only, without knowledge of the things being measured.
_OPERATORS = {
    ">": "gt",
    "<": "lt",
    ">=": "ge",
    "<=": "le",
    "≥": "ge",
    "≤": "le",
    "=": "eq",
    "exactly": "eq",
    "more than": "gt",
    "greater than": "gt",
    "above": "gt",
    "over": "gt",
    "after": "gt",
    "less than": "lt",
    "fewer than": "lt",
    "below": "lt",
    "under": "lt",
    "before": "lt",
    "at least": "ge",
    "no less than": "ge",
    "not less than": "ge",
    "minimum of": "ge",
    "at most": "le",
    "no more than": "le",
    "not more than": "le",
    "maximum of": "le",
    "up to": "le",
    "on or after": "ge",
    "on or before": "le",
    "no fewer than": "ge",
}
_AMOUNT = re.compile(
    r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\d|\.\d)|\b(?:" + "|".join(_CARDINAL) + r")\b", re.I
)
_BEFORE = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(_OPERATORS, key=len, reverse=True))) + r")\s*$", re.I)
_AFTER = re.compile(r"\s*(%|°[CF]|[^\W\d_]+(?:/[^\W\d_]+)?)", re.I)
_CURRENCY = re.compile(r"([$£¥€₹])\s*$")
_MONTHS = {m.casefold(): n for n, m in enumerate(month_name) if m}
_MONTH = "(?:" + "|".join(_MONTHS) + ")"
_DATE = re.compile(
    rf"(?<!\w)(?:\d{{4}}-\d\d-\d\d|\d{{1,2}}\s+{_MONTH}\s+\d{{4}}|{_MONTH}\s+\d{{1,2}},?\s+\d{{4}})(?!\w)", re.I
)
_DATE_PREFIX = re.compile(r"\b(by|since|from|through|until|on|in)\s*$", re.I)
_STOP = {
    "as",
    "at",
    "and",
    "or",
    "nor",
    "for",
    "per",
    "on",
    "by",
    "of",
    "in",
    "to",
    "is",
    "are",
    "but",
    "with",
    "without",
    "not",
    "no",
    "who",
    "that",
    "than",
    "which",
    "before",
    "after",
    "through",
    "from",
}
_SCALE = {
    "g": ("mass", 1),
    "kg": ("mass", 1000),
    "mg": ("mass", "0.001"),
    "mm": ("length", 1),
    "cm": ("length", 10),
    "in": ("length", "25.4"),
    "ft": ("length", "304.8"),
    "m": ("length", 1000),
    "km": ("length", 1_000_000),
    "ms": ("duration", 1),
    "s": ("duration", 1000),
    "min": ("duration", 60000),
    "h": ("duration", 3_600_000),
    "mW": ("power", "0.001"),
    "W": ("power", 1),
    "kW": ("power", 1000),
    "MW": ("power", 1_000_000),
    "Pa": ("pressure", 1),
    "hPa": ("pressure", 100),
    "kPa": ("pressure", 1000),
    "mL": ("volume", 1),
    "L": ("volume", 1000),
}


def measurement_key(node, bound):
    """Normalize the grammatical edges of an exact key. Keep interior connectives."""
    terms = node.text[: bound.start - node.start].casefold().split()
    if terms and terms[0] in {"a", "an", "the"}:
        terms = terms[1:]
    if terms and terms[-1] in {"of", "is", "are"}:
        terms = terms[:-1]
    return " ".join(terms)


def cardinal(word):
    text = word.casefold()
    if text in _CARDINAL:
        return int(_CARDINAL[text])
    if re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)", text) and len(text) <= 10:
        return int(text.replace(",", ""))
    return None


def _day(raw):
    if "-" in raw:
        return date.fromisoformat(raw)
    first, second, year = raw.replace(",", "").casefold().split()
    day, month = (first, second) if first.isdigit() else (second, first)
    if month not in _MONTHS:
        raise ValueError("Unrecognized calendar month")
    return date(int(year), _MONTHS[month], int(day))


def _date_bound(prefix, start, end, value, unit):
    sign = _BEFORE.search(prefix) or _DATE_PREFIX.search(prefix)
    comp = "eq"
    if sign:
        word = sign[1].casefold()
        comp = _OPERATORS.get(
            word, {"by": "le", "since": "ge", "from": "ge", "through": "le", "until": "lt"}.get(word, "eq")
        )
        start -= len(prefix) - sign.start()
    return Bound(comparison=comp, value=value, unit=unit, start=start, end=end)


def bounds(text: str, offset=0) -> tuple[Bound, ...]:
    # Preserve character offsets. A mathematical minus is the same sign as
    # an ASCII minus. Do not conflate range separators with that sign.
    text = text.replace("−", "-")
    if len(text) > 16_000:
        raise ValueError("Split this measurement context")
    out = [
        _date_bound(
            text[: m.start()], offset + m.start(), offset + m.end(), str(_day(m[0]).toordinal()), "calendar_day"
        )
        for m in _DATE.finditer(text)
    ]
    if len(out) > 8:
        raise ValueError("Split expressions with more than eight dates")
    dates = tuple(out)
    for match in _AMOUNT.finditer(text):
        if any(d.start <= offset + match.start() < d.end for d in dates):
            continue
        value = match.group().casefold()
        raw = _CARDINAL.get(value, value).replace(",", "").lstrip("+")
        prefix = text[: match.start()]
        if (
            len(raw) == 4
            and raw.isdigit()
            and raw[0] != "0"
            and (_DATE_PREFIX.search(prefix) or re.search(r"\b(?:before|after)\s*$", prefix, re.I))
        ):
            out.append(_date_bound(prefix, offset + match.start(), offset + match.end(), raw, "calendar_year"))
            if len(out) > 8:
                raise ValueError("Split expressions with more than eight quantities")
            continue
        currency = _CURRENCY.search(prefix)
        if currency:
            prefix = prefix[: currency.start()]
        sign = _BEFORE.search(prefix)
        suffix = _AFTER.match(text, match.end())
        unit = suffix[1] if suffix and suffix[1].casefold() not in _STOP else ""
        # Only a terminal symbol can be distinguished from a following
        # time, place or denominator here. Never guess from the field name.
        if suffix and suffix[1] == "in" and raw[:1].isdigit() and text[suffix.end():].strip() in {"", "."}:
            unit = "in"
        if sign and sign[1].casefold() not in _OPERATORS:
            raise ValueError("Unrecognized bound")
        comp = _OPERATORS[sign[1].casefold()] if sign else "eq"
        start = sign.start() if sign else len(prefix)
        end = suffix.end() if unit else match.end()
        if currency:
            unit = currency[1]
            end = match.end()
        if tail := re.match(r"\s+or\s+(more|less|fewer)\b", text[match.end() :], re.I):
            comp = "ge" if tail[1].casefold() == "more" else "le"
            after = match.end() + tail.end()
            suffix = _AFTER.match(text, after)
            unit = suffix[1] if suffix and suffix[1].casefold() not in _STOP else ""
            end = suffix.end() if unit else after
        out.append(Bound(comparison=comp, unit=unit, value=raw, start=start + offset, end=end + offset))
        if len(out) > 8:
            raise ValueError("Split expressions with more than eight quantities")
    out.sort(key=lambda b: b.start)
    for i, (first, last) in enumerate(zip(out, out[1:])):
        between = re.search(r"\bbetween\s*$", text[: first.start - offset], re.I)
        separator = text[first.end - offset : last.start - offset].strip().casefold()
        if (between and separator == "and" or separator in {"to", "–"}) and first.comparison == last.comparison == "eq":
            out[i] = first.model_copy(
                update={
                    "comparison": "ge",
                    "unit": first.unit or last.unit,
                    "start": between.start() + offset if between else first.start,
                }
            )
            out[i + 1] = last.model_copy(update={"comparison": "le", "unit": last.unit or first.unit})
    return tuple(out)


def interval(bound):
    scale, factor = _SCALE.get(bound.unit, ("literal:" + bound.unit, 1))
    with localcontext() as context:
        context.prec = 52
        value = Decimal(bound.value) * Decimal(factor)
    op = bound.comparison
    first = last = value
    if bound.unit == "calendar_year":
        scale = "literal:calendar_day"
        first = Decimal(date(int(value), 1, 1).toordinal())
        last = Decimal(date(int(value), 12, 31).toordinal())
    low = (last if op == "gt" else first, int(op == "gt")) if op in ("eq", "gt", "ge") else (Decimal("-Infinity"), 0)
    high = (first if op == "lt" else last, -int(op == "lt")) if op in ("eq", "lt", "le") else (Decimal("Infinity"), 0)
    return scale, low, high


def compare(expected: Bound, observed: Bound) -> Status:
    """A tighter bound proves a weaker one. Overlap by itself proves neither direction."""
    return entails((expected,), (observed,))


def is_count_unit(unit: str) -> bool:
    """Open-vocabulary count nouns use literal units. Never fold SI symbols."""
    return (
        len(unit) > 2 and unit.isalpha() and unit.islower() and unit not in _SCALE and not unit.startswith("calendar_")
    )


def intersection(values):
    """One scalar measurement or one nonempty interval.

    Mixed dimensions, multiple point readings or inverted endpoints are
    unresolved. Do not retain just a favorable part of an observation.
    """
    if len(values) not in (1, 2):
        return None
    scale, left, right = interval(values[0])
    if len(values) == 2:
        if tuple(v.comparison for v in values) != ("ge", "le"):
            return None
        unit, start, end = interval(values[1])
        if unit != scale:
            return None
        left, right = max(left, start), min(right, end)
    return (scale, left, right) if left <= right else None


def entails(wanted, actual, *, denied=False):
    """Set inclusion over all possible values, including a negated range."""
    requirement, observed = intersection(wanted), intersection(actual)
    if not requirement or not observed or requirement[0] != observed[0]:
        return Status.UNKNOWN
    _, low, high = requirement
    _, left, right = observed
    if not denied:
        candidates = [(left, right)]
    else:
        # A denial licenses the complement of the observed range. A denial
        # of a particular value cannot deny every bound containing it.
        candidates = []
        if left[0].is_finite():
            candidates.append(((Decimal("-Infinity"), 0), (left[0], left[1] - 1)))
        if right[0].is_finite():
            candidates.append(((right[0], right[1] + 1), (Decimal("Infinity"), 0)))
    if candidates and all(high < a or b < low for a, b in candidates):
        return Status.CONTRADICTED
    if candidates and all(low <= a and b <= high for a, b in candidates):
        return Status.SUPPORTED
    return Status.UNKNOWN


def scalar_unit(unit):
    """Recognized scale symbols, distinct from open-world count nouns."""
    return unit in _SCALE
