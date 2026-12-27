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
    "m": ("length", 1000),
    "km": ("length", 1_000_000),
    "ms": ("duration", 1),
    "s": ("duration", 1000),
    "min": ("duration", 60000),
    "h": ("duration", 3_600_000),
    "W": ("power", 1),
    "kW": ("power", 1000),
    "MW": ("power", 1_000_000),
    "Pa": ("pressure", 1),
    "hPa": ("pressure", 100),
    "kPa": ("pressure", 1000),
    "mL": ("volume", 1),
    "L": ("volume", 1000),
}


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
    scale, low, high = interval(expected)
    actual, left, right = interval(observed)
    if actual != scale:
        return Status.UNKNOWN
    if right < low or left > high:
        return Status.CONTRADICTED
    if low <= left and right <= high:
        return Status.SUPPORTED
    return Status.UNKNOWN
