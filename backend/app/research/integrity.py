"""Conservative publication-date and numerical corroboration primitives.

A recent publication is not proof that the events it describes are recent.
All date observations are publisher declarations, not independent validation.
"""
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from time import time
from typing import NamedTuple

WINDOWS = {"day": 1, "week": 7, "month": 30, "year": 365}
_DIGIT = re.compile(r"\d")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}(?:$|T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?)$")
ISO_DATE = re.compile(r"(?<![\w\d])\d{4}-\d{2}-\d{2}(?![\d-])")
VERSION = re.compile(r"(?<![\d.])\d+(?:\.\d+){2,}(?!\d|[.,]\d)")
UNITS = (
    r"percentage points?|percent(?:age)?|%|bps|basis points?|"
    r"usd|ngn|eur|gbp|cad|aud|jpy|inr|zar|naira|dollars?|euros?|pounds?|"
    r"gb|tb|mb|kb|gib|tib|mib|kwh|mwh|kw|mw|watts?|w|"
    r"ghz|mhz|khz|hz|kg|mg|g|tonnes?|tons?|kilograms?|milligrams?|grams?|"
    r"km|cm|mm|m|(?:kilo|centi|milli)?(?:metres?|meters?)|miles?|feet|foot|ft|inch(?:es)?|yards?|yd|litres?|liters?|"
    r"milliseconds?|ms|seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
    r"million|billion|trillion|thousand"
)
GROUPED = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?")
SPACED = re.compile(r"(?<![\w.,])\d{1,3}(?:[ \u202f\u00a0]\d{3})+(?!\d)")
ADJACENT = re.compile(r"(?<![\w.,])\d{1,3}(?: +\d{1,3})+(?!\d)")
DECIMAL_TOKEN = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)+(?!\d|[.,]\d)")
PERIOD = re.compile(r"(?<![\w€£$₦.])(?:\d{4}-\d\d-\d\d|(?:19|20)\d\d)\b")
NUMBER = re.compile(
    r"(?<![\w.,])(?=\S)(?P<sign>[+\-−])?\s*(?P<symbol>₦|€|£|\$)?\s*"
    r"(?P<currency>USD|NGN|EUR|GBP|CAD|AUD|JPY|INR|ZAR)?\s*"
    r"(?P<value>" + GROUPED.pattern + r"|\d{1,3}(?:\.\d{3})+,\d+|\d+(?:[.,]\d+)?|\.\d+)(?!\d|[.,]\d)"
    r"(?:\s*(?P<scale>thousand|million|billion|trillion)\b)?"
    r"(?:\s*(?P<unit>" + UNITS + r")(?=\b|(?<=%)))?"
    r"(?:(?:\s*/\s*|\s+per\s+)(?P<per>[^\W\d_]+)\b)?", re.I
)
CURRENCIES = {"₦": "NGN", "€": "EUR", "£": "GBP", "$": "$",
              "naira": "NGN", "dollar": "$", "dollars": "$", "euro": "EUR", "euros": "EUR",
              "pound": "GBP", "pounds": "GBP"}
MONEY = {"USD", "NGN", "EUR", "GBP", "CAD", "AUD", "JPY", "INR", "ZAR", "$"}
_FREQUENCY = {"hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month",
              "quarterly": "quarter", "annual": "year", "annually": "year", "yearly": "year"}
FIELD_RATE = r"(?:" + "|".join(_FREQUENCY) + r"|per (?:hour|day|week|month|quarter|year|unit))"
_FIELD_CURRENCY = re.compile(r" \(([A-Z]{3})\)$")
_DOLLAR = {"USD", "CAD", "AUD"}
_RATE = re.compile(r"\b(" + "|".join(_FREQUENCY) + r")\b|(?:/|\b(?:per|each|every|an?)\s+)"
                   r"(hour|day|week|month|quarter|year)\b|\bper\s+([^\W\d_]+)\b|"
                   r"\bevery\s+(\w+\s+(?:hour|day|week|month|quarter|year)s?)\b", re.I)
# A frequency may modify a publication or an observation used as the
# source. Bind an amount only through a local measurement predicate.
_MEASURE = r"(?:is|are|was|were|of|equals?|costs?|totals?|totalled|totaled|reaches|reached)"
_INTRODUCTION = re.compile(r"\b(?:in|from|during|according to|based on|per)\s+"
                           r"(?:(?:a|an|the|this|that|its|our|their|your)\s+)?$", re.I)
_PREFIX = re.compile(r"\s*(?:(?:(?P<modifier>[\w-]+)\s+)?[\w-]+(?:\s+(?:for|of|on|at|from)"
                     r"(?:\s+[\w-]+){1,2})?\s*(?:\b" + _MEASURE + r"\b|[:=]))?\s*", re.I)
_RATE_NAME = r"(?:[\w'.+#&()/-]+(?<!\.)|(?:[^\W\d_]\.){2,9})"
_NAMED_PRICE = re.compile(rf"(?<!\s)\s+(?:price|cost)\s+of(?:\s+{_RATE_NAME}){{1,12}}?"
                          r"\s+(?:is|was|equals?|totals?)\s+", re.I)
_BILLING = r"(?:paid|payable|billed|charged)"
_TAIL = re.compile(r"\s*,?\s*(?:" + _BILLING + r"\s+)?", re.I)
_ITEM_WORD = (r"(?!(?:a|an|at|by|for|from|in|into|on|to|of|during|as|and|or|the|each|every|"
              r"according|with|per|is|are|was|were|" + "|".join(_FREQUENCY) + r")\b)([^\W\d_]+)")
_ITEM = re.compile(r"\s+" + _ITEM_WORD + r"(?:\s+" + _ITEM_WORD + r")?\s*", re.I)
_AMOUNT_START = r"(?=(?:[+\-−]\s*)?(?:[$£€₦]\s*)?(?:(?:USD|NGN|EUR|GBP|CAD|AUD|JPY|INR|ZAR)\s*)?[.,]?\d)"
_BOUND = re.compile(r"\b(?:(?P<maximum>up to|at most|no more than|not more than)|"
                    r"(?P<minimum>at least|(?:no|not) (?:less|fewer) than|start(?:s|ing)? (?:at|from))|"
                    r"(?P<under>less than|fewer than|below|under)|(?P<over>more than|above|over))\s+"
                    + _AMOUNT_START + r"|(?P<operator><=|>=|[<>≤≥])", re.I)
_APPROXIMATE = re.compile(r"(?:\b(?:approximately|approx\.?|about|around|roughly|estimated)\s+|[~≈]\s*)"
                          + _AMOUNT_START, re.I)
_CHANGE = re.compile(r"\b(by|(?<!up )to)\s+" + _AMOUNT_START, re.I)
_OPERATORS = {"<": "under", ">": "over", "<=": "maximum", ">=": "minimum", "≤": "maximum", "≥": "minimum"}
_DATE_RELATION = re.compile(r"\b(before|after|since|until|by|prior to|earlier than|later than)\s+(?="
                            + PERIOD.pattern + ")", re.I)
SCALE_EXPONENTS = {"thousand": 3, "million": 6, "billion": 9, "trillion": 12}
ALIASES = {"percent": "%", "percentage": "%", "percentage point": "pp", "percentage points": "pp",
           "basis point": "bps", "basis points": "bps", "watts": "w", "watt": "w",
           "milliseconds": "ms", "millisecond": "ms", "seconds": "second", "minutes": "minute",
           "hours": "hour", "days": "day", "weeks": "week", "months": "month", "years": "year",
           "metres": "m", "metre": "m", "meters": "m", "meter": "m", "miles": "mile",
           "feet": "ft", "foot": "ft", "inches": "inch", "yd": "yard", "yards": "yard"}
for short, names in {
    "g": ("gram",), "kg": ("kilogram",), "mg": ("milligram",), "tonne": ("tonne",), "ton": ("ton",),
    "km": ("kilometre", "kilometer"), "cm": ("centimetre", "centimeter"), "mm": ("millimetre", "millimeter"),
    "litre": ("litre", "liter"),
}.items():
    for name in names:
        ALIASES[name] = ALIASES[name + "s"] = short


def qualifiers(text):
    """Keep limitations attached to the same statement as its observation."""
    flags = set()
    if re.search(r"\bnot\b(?!\s+(?:only|less than|more than|fewer than)\b)|n['’]t\b|\b(?:never|no longer)\b", text, re.I):
        flags.add("negated")
    if re.search(r"\b(?:untrue|false|incorrect|debunked|unfounded|misleading|inaccurate|unverified)\b"
                 r"|\b(?:den(?:y|ies|ied)|reject(?:s|ed)?|disput(?:e|es|ed)|refut(?:e|es|ed))\s+"
                 r"(?:(?:a|the|these|those|any|earlier)\s+)?(?:that|claims?|reports?|allegations?|rumou?rs?)\b", text, re.I):
        flags.add("disputed")
    if re.search(r"\b(?:if|could|would|might|possibly|potentially|hypothetical(?:ly)?|pending|subject to|unless)\b"
                 r"|\bmay\s+[a-z]", text, re.I):
        flags.add("conditional")
    if re.search(r"\b(?:proposed|expected|scheduled|plans? to|planned to|hopes? to)\b", text, re.I):
        flags.add("prospective")
    if re.search(r"\b(?:previously|formerly|historically)\b", text, re.I):
        flags.add("historical")
    for relation in _DATE_RELATION.finditer(text):
        flags.add("time_" + relation[1].casefold())
    for change in _CHANGE.finditer(text):
        flags.add("amount_" + change[1].casefold())
    if _APPROXIMATE.search(text):
        flags.add("approximate")
    # Strict and inclusive bounds on the same value are not interchangeable.
    for match in _BOUND.finditer(text):
        flags.add(_OPERATORS[match["operator"]] if match["operator"] else match.lastgroup)
    if re.search(r"\d\s*(?:[-–—]|to|through)\s*[$£€₦]?\d", ISO_DATE.sub("", text), re.I):
        # The "to" between endpoints describes a range, not a change
        # from an initial value to the asserted measurement.
        flags.discard("amount_to")
        flags.add("range")
    return frozenset(flags)


def parse_date(value, now=None):
    if not isinstance(value, str) or not ISO.fullmatch(value.strip()):
        return None
    value = value.strip()
    now = now or datetime.now(timezone.utc)
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        instant = instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    if instant > now:
        return None
    # A date-only or timezone-free declaration cannot prove hour-level timing.
    return value if len(value) == 10 else instant.date().isoformat() if datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None else instant.isoformat()


def publication_date(observations, now=None):
    """Resolve explicit date declarations; conflict means no accepted date."""
    valid = [(origin, parsed) for origin, value in observations if (parsed := parse_date(value, now))]
    if observations and not valid:
        return None, {"status": "invalid_or_future", "observations": []}
    days = {datetime.fromisoformat(date).date() for _, date in valid}
    if len(days) > 1:
        return None, {"status": "conflicting", "observations": valid[:8]}
    if not valid:
        return None, {"status": "unknown", "observations": []}
    # Use day precision when declarations disagree within the same day.
    dates = {date for _, date in valid}
    value = valid[0][1] if len(dates) == 1 else next(iter(days)).isoformat()
    return value, {"status": "publisher_declared", "observations": valid[:8]}


def freshness_status(value, window, now=None):
    if not window:
        return "not_requested"
    now = now or datetime.now(timezone.utc)
    parsed = parse_date(value, now)
    if not parsed:
        return "unknown"
    instant = datetime.fromisoformat(parsed)
    instant = instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant
    cutoff = now - timedelta(days=WINDOWS[window])
    # For day-only metadata, require the entire possible interval to be
    # inside the rolling window; boundary dates remain unestablished.
    if len(parsed) == 10:
        if instant + timedelta(days=1) <= cutoff:
            return "stale"
        if instant < cutoff:
            return "unknown"
    return "fresh" if instant >= cutoff else "stale"


def claim_freshness(ids, evidence, sources, window, now=None):
    statuses = []
    for identifier in ids:
        row = evidence[identifier]
        source = sources[row["source_id"]]
        # The source record, not the model or duplicated evidence metadata,
        # is the authority for the declared publication date.
        statuses.append(freshness_status(source.get("published_at"), window, now))
    if not window:
        return "not_requested"
    if statuses and all(status == "fresh" for status in statuses):
        return "fresh"
    if "fresh" in statuses:
        return "mixed"
    if statuses and all(status == "stale" for status in statuses):
        return "stale"
    return "unknown"


def offer_is_current(observed_at, valid_until=None, now=None):
    if not isinstance(observed_at, (int, float)) or isinstance(observed_at, bool):
        return False
    current = time() if now is None else now.timestamp()
    age = current - observed_at
    if not 0 <= age <= 120:
        return False
    if valid_until:
        if not isinstance(valid_until, str) or not ISO.fullmatch(valid_until):
            return False
        try:
            now = now or datetime.fromtimestamp(current, timezone.utc)
            end = datetime.fromisoformat(valid_until.replace("Z", "+00:00"))
            if len(valid_until) == 10:
                return now.date() <= end.date()
            # A timestamp without timezone cannot establish an exact expiry.
            if end.tzinfo is None:
                return False
            return now <= end
        except (ValueError, OverflowError):
            return False
    return True


def observed_offer_time(retrieved, headers):
    age = headers.get("age", "0")
    if not isinstance(age, str) or not re.fullmatch(r"\d{1,10}", age, re.ASCII):
        return None
    return retrieved - int(age)


def _is_count(number):
    return (not any(number[field] for field in ("symbol", "currency", "unit", "per"))
            and not PERIOD.fullmatch(number["value"]))


def counted_labels(text):
    """Recognize a short counted noun phrase, stopping before a preposition or rate."""
    for number in NUMBER.finditer(text):
        if _is_count(number) and (item := _ITEM.match(text, number.end())):
            yield from (word.casefold() for word in item.groups() if word)


def _rate_price(text, marker):
    """A numbered model can intervene before the actual monetary value.

    Only the complete local price construction may skip numeric tokens.
    Preserve the narrower adjacent-number rule for unrelated predicates.
    """
    phrase = _NAMED_PRICE.match(text, marker.end(), marker.end() + 220)
    if not phrase or _INTRODUCTION.search(text, max(0, marker.start() - 48), marker.start()):
        return None
    if value := NUMBER.match(text, phrase.end()):
        suffix = value["unit"] or ""
        if value["symbol"] or value["currency"] or suffix.upper() in MONEY or suffix.casefold() in CURRENCIES:
            return value


def _rate_bindings(text):
    """Map amount offsets to periods using adjacent amounts in a single pass."""
    if not _RATE.search(text):
        return set(), {}
    periods, bindings = set(), {}
    amounts = iter(NUMBER.finditer(text))
    left, right, end = None, next(amounts, None), 0
    for marker in _RATE.finditer(text):
        period = _FREQUENCY[marker[1].casefold()] if marker[1] else (marker[2] or marker[3] or marker[4]).casefold()
        while right and right.start() < marker.start():
            left, right = right, next(amounts, None)
            end = left.end()
        # An intervening counted item can itself have a denominator.
        # NUMBER already handles direct non-time units such as mg/kg.
        counted = left and _is_count(left) and _ITEM.fullmatch(text, end, marker.start())
        if marker[3] and not counted:
            continue
        if left and (end > marker.start() or _TAIL.fullmatch(text, end, marker.start()) or counted):
            bindings[left.start()] = period
            end = max(end, marker.end())
        elif marker[1] and right and (price := _rate_price(text, marker)):
            bindings[price.start()] = period
        elif marker[1] and right and (phrase := _PREFIX.fullmatch(text, marker.end(), right.start())):
            # An introductory source phrase can end immediately before
            # the measured subject. Do not bind across that boundary.
            if phrase["modifier"] and _INTRODUCTION.search(text, max(0, marker.start() - 48), marker.start()):
                continue
            bindings[right.start()] = period
        elif left or right:
            continue
        # Keep an explicit interval on an amount-free comparison request.
        periods.add(period)
    return periods, bindings


def rate_periods(text):
    """Keep explicit intervals apart. No monthly/annual conversion is implicit."""
    return _rate_bindings(text)[0]


def currency_label(label, unit):
    """A currency suffix can confirm an observed unit, never supply a missing one."""
    if currency := _FIELD_CURRENCY.search(label):
        if currency[1] != unit and not (unit == "$" and currency[1] in _DOLLAR):
            return ""
        label = label[:currency.start()]
    return label


def same_measure_role(left, right, values):
    """Require a matching observed unit before accepting alternate wording."""
    for unit, _ in values:
        base, _, interval = unit.partition("/")
        if base in MONEY and {left, right} <= {"cost", "costs", "price", "prices"}:
            return True
        if interval and _FREQUENCY.get(left, left) == _FREQUENCY.get(right, right) == interval:
            return True
    return False


def quantities(text):
    """Normalize exact numerical observations, not arbitrary calculations."""
    text = str(text)
    if not _DIGIT.search(text):
        return set()
    text = SPACED.sub(lambda m: "".join(m.group().split()), text)
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    found = set()
    # ISO dates and dotted software versions cannot be decomposed into
    # independent numbers that happen to match unrelated facts.
    for pattern, kind in ((ISO_DATE, "date"), (VERSION, "version")):
        for match in pattern.finditer(text):
            if kind == "date":
                try:
                    datetime.fromisoformat(match.group())
                except ValueError:
                    found.add(("ambiguous_date", match.group()))
                    continue
            found.add((kind, match.group()))
        text = pattern.sub(" ", text)
    # A malformed thousands group must not yield two independently
    # attributable amounts. Table observations are parsed cell by cell.
    for match in ADJACENT.finditer(text):
        found.add(("ambiguous_number", match.group()))
    text = ADJACENT.sub(" ", text)
    # Preserve ranges as two positive endpoints rather than a negative second
    # value. Explicit standalone minus signs remain meaningful.
    text = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " to ", text)
    # A malformed grouped value must not disappear from the claim or
    # supply a shorter numeric prefix as evidence for a different value.
    for token in DECIMAL_TOKEN.finditer(text):
        if not NUMBER.fullmatch(token.group()):
            found.add(("ambiguous_number", token.group()))
    intervals, bindings = _rate_bindings(text)
    for match in NUMBER.finditer(text):
        if match.end() < len(text) and text[match.end()].isalnum():
            # Unknown attached unit or scientific notation. A numeric prefix
            # of such a token cannot independently support another measure.
            found.add(("ambiguous_number", match.group()))
            continue
        try:
            # Build the exponent directly. Multiplying even by one under
            # the default decimal context can round long identifiers.
            exponent = SCALE_EXPONENTS.get((match["scale"] or "").casefold(), 0)
            # Only strip grouping separators after validating all groups,
            # including the initial one. Otherwise a comma is decimal.
            raw = match["value"]
            if GROUPED.fullmatch(raw):
                digits = raw.replace(",", "")
            elif "," in raw:
                digits = raw.replace(".", "").replace(",", ".")
            else:
                digits = raw
            value = Decimal(f"{digits}e{exponent}")
            if match["sign"] in {"-", "−"}:
                value = value.copy_negate()
        except InvalidOperation:
            continue
        raw_unit = match["unit"] or ""
        # A lowercase milli prefix is distinct from uppercase mega.
        unit = raw_unit if raw_unit in {"mW", "mWh", "mHz"} else raw_unit.casefold()
        if unit in SCALE_EXPONENTS:
            found.add(("ambiguous_scale", value))
            continue
        prefix = (match["currency"] or "").upper() or CURRENCIES.get(match["symbol"], "")
        suffix = CURRENCIES.get(unit, unit.upper() if unit.upper() in MONEY else "")
        if prefix and unit and prefix != suffix:
            found.add(("ambiguous_currency", value))
            continue
        unit = prefix or suffix or ALIASES.get(unit, unit)
        if len(intervals) > 1 and (unit or not PERIOD.fullmatch(match["value"])):
            # Multiple possible payment or measurement intervals in
            # one clause require disambiguation before comparison.
            found.add(("ambiguous_interval", value))
            continue
        if match["per"]:
            denominator = match["per"].casefold()
            unit += "/" + ALIASES.get(denominator, denominator)
        elif match.start() in bindings and (unit or not PERIOD.fullmatch(match["value"])):
            unit += "/" + bindings[match.start()]
        found.add((unit, value))
    return found


def _clauses(text):
    boundaries = (r"(?<=[.!?;])\s+|(?<!\d{4})(?<!\d\d-\d\d),(?!\s+(?i:" + _BILLING
                  + r")\b)\s+|\s+(?i:and|while|whereas|but)\s+")
    if re.search(r"\.[^\W\d_]\.\s", text) and _RATE.search(text):
        # A period before whitespace inside this grammar can only close
        # dotted initials. Splitting there would orphan the price interval.
        text = _NAMED_PRICE.sub(lambda match: re.sub(r"\.(?=\s)", "", match[0]), text)
    for part in re.split(boundaries, text):
        # Rendered lists can omit both punctuation and conjunctions.
        # Split repeated same-unit amounts at intervening subject labels.
        # Keep dates and years attached to their observation. Replacing
        # them with equal-width spaces preserves the split offsets.
        measures = PERIOD.sub(lambda m: " " * len(m.group()), part)
        amounts = quantities(measures)
        start = 0
        if len({unit for unit, _ in amounts}) < len(amounts):
            matches = list(NUMBER.finditer(measures))
            for left, right in zip(matches, matches[1:]):
                gap = part[left.end():right.start()]
                labels = re.findall(r"[^\W\d_]+", gap.casefold())
                if set(labels) - {"to", "or", "through", "until", "vs", "versus"}:
                    boundary = left.end()
                    # In repeated suffix-style rows the first date follows
                    # its value. With a prior prefix date, the next date
                    # instead belongs to the following row.
                    if not PERIOD.search(part, start, boundary) and (period := PERIOD.search(gap)):
                        boundary += period.end()
                    yield part[start:boundary]
                    start = boundary
        yield part[start:]


def _identifiers(text):
    # Keep mixed names as one unit. Splitting a model code into letters and
    # a number would allow a quantity to migrate to a sibling model.
    return {word.casefold() for word in re.findall(r"\b[^\W\d_]+\d+\w*\b", text)}


def _measurements(text):
    """Keep distinguishable entity, date and column tokens beside their values."""
    # Split independent observations before matching. Retain a date or year
    # as a local anchor so it cannot migrate to a neighbouring observation.
    if not _DIGIT.search(text):
        return
    for part in _clauses(text):
        values = quantities(part)
        if not values:
            continue
        anchors = set(re.findall(r"[^\W\d_]{2,}", NUMBER.sub(" ", part).casefold()))
        anchors.update(_identifiers(part))
        anchors -= {"the", "and", "was", "are", "is", "of", "in", "at", "by", "for", "as", "to",
                    "on", "it", "its", "were", "has", "had", "with", "an", "from", "or", "this"}
        if len(values) > 1:
            anchors.update(PERIOD.findall(part))
        yield part, values, anchors


class Witness(NamedTuple):
    values: set
    words: set
    scope: frozenset
    column: str = ""
    item: str = ""

    def matches_column(self, claim):
        if not self.column:
            return True
        label = re.sub(r"\([^()]{1,20}\)\s*$", "", self.column)
        keys = {term.removesuffix("s") for term in re.findall(r"[^\W\d_]{2,}", label)}
        if keys:
            stated = {term.removesuffix("s") for term in re.findall(r"[^\W\d_]{2,}", claim.casefold())}
            return bool(keys & stated)
        # A numeric period can label a column without being a body value.
        return bool(set(PERIOD.findall(self.column)) & set(PERIOD.findall(claim)))


def _table_observations(cells, header):
    """Use only aligned cells. Dates in the first row qualify body values."""
    if (not isinstance(cells, list) or not isinstance(header, list) or len(header) != len(cells)
            or not all(isinstance(v, str) for v in cells + header)
            or not all(v.strip() for v in header) or len({s.casefold().strip() for s in header}) != len(header)):
        return
    dates = {i for i, (name, cell) in enumerate(zip(header, cells)) if PERIOD.fullmatch(cell)
             and re.search(r"\b(?:year|period|date)\b", name, re.I)}
    item = " ".join(c for i, c in enumerate(cells) if i in dates or not quantities(c))
    for name, cell in zip(header, cells):
        qualifier = re.search(r"\(([^()]{1,20})\)\s*$", name)
        column_unit = ""
        if qualifier and re.fullmatch(UNITS, qualifier[1], re.I):
            column_unit = next(iter(quantities("1 " + qualifier[1])))[0]
        for part, values, anchors in _measurements(cell):
            if column_unit:
                if any(unit and unit != column_unit for unit, value in values):
                    continue
                values = {(column_unit, value) for _, value in values}
            anchors.update(re.findall(r"[^\W\d_]{2,}", f"{item} {name}".casefold()))
            anchors.update(_identifiers(item))
            anchors.update(PERIOD.findall(name))
            anchors.update(PERIOD.findall(item))
            yield Witness(values, anchors, qualifiers(part), name.strip().casefold(), item.strip().casefold())


def _observations(quote):
    # Structured evidence is parsed, not treated as arbitrary JSON
    # punctuation. Bind a retailer price to its declared currency and item.
    try:
        data = json.loads(quote) if quote.startswith("{") else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        yield from (Witness(values, anchors, qualifiers(part)) for part, values, anchors in _measurements(quote))
        return
    cells, header = data.get("cells"), data.get("first_row")
    if "cells" in data or "first_row" in data:
        yield from _table_observations(cells, header)
        return
    offer = data.get("offer")
    if isinstance(offer, dict):
        price, currency = offer.get("price"), offer.get("priceCurrency")
        if isinstance(price, str) and isinstance(currency, str) and currency:
            for part, values, anchors in _measurements(currency + " " + price):
                anchors.add("price")
                anchors.update(re.findall(r"[^\W\d_]{2,}", str(data.get("product", "")).casefold()))
                anchors.update(_identifiers(str(data.get("product", ""))))
                yield Witness(values, anchors, qualifiers(part))
        data = {**data, "offer": {k: v for k, v in offer.items() if k not in {"price", "priceCurrency"}}}
    stack = [data]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
            yield from (Witness(values, anchors, qualifiers(part)) for part, values, anchors in _measurements(str(value)))


def table_statements(quote, claim=None):
    """Index only comparable, explicitly aligned row and column coordinates."""
    if not quote.startswith("{") or '"cells"' not in quote:
        return
    target = quantities(claim) if claim else None
    for row in _observations(quote):
        if not row.column or not row.item or len(row.values) != 1:
            continue
        unit, value = next(iter(row.values))
        if unit.startswith("ambiguous_"):
            continue
        if target is not None and ((unit, value) not in target or not row.matches_column(claim)):
            continue
        yield ("different_value", "table", row.item, row.column, unit, row.scope), value


def numerical_support(claim, quotes):
    """Check exact amounts and local attribution, not pooled token presence.

    If several observations have amounts in the same unit, a named context
    from the claim must follow its amount. Unmatched words are left to the
    semantic verifier. This deliberately does not infer new conversions.
    """
    expected = list(_measurements(claim))
    if not expected:
        return True
    witnesses = defaultdict(list)
    context = defaultdict(set)
    for quote in quotes:
        for row in _observations(quote):
            for amount in row.values:
                witnesses[amount].append(row)
                context[amount[0]].update(row.words)
    for part, values, anchors in expected:
        # A simple subject and predicate cannot be supported by another
        # subject's amount, even when that is the only number retrieved.
        names = {w.casefold() for w in re.findall(r"\b[A-Z][^\W\d_]+", part)} & anchors
        names.update(_identifiers(part))
        scope = qualifiers(part)
        # A range report may summarize two exact observations. The reverse
        # is not safe: one endpoint is never proof of an exact value.
        allowed_scopes = {scope}
        if "range" in scope and len(values) == 2 and len({v[0] for v in values}) == 1:
            allowed_scopes.add(scope - {"range"})
        periods = set(PERIOD.findall(part))
        measured = {v for v in values if v[0] not in {"", "date"} or str(v[1]) not in periods}
        for value in values:
            if value[0].startswith("ambiguous_"):
                return False
            # Require the date on every other quantity, even if it came
            # from the column label. An isolated date still needs a witness.
            if measured and value not in measured:
                continue
            shared = names | (anchors & context[value[0]]) | {a for a in anchors if a[0].isdigit()}
            if not any(shared <= row.words and row.scope in allowed_scopes and row.matches_column(part)
                       for row in witnesses[value]):
                return False
    return True


def quoted_support(claim, quotes):
    # Match entire words, including single-token status labels. Substrings
    # like "approved" in "unapproved" must not verify the opposite status.
    phrases = re.findall(r'["“]([^"”\n]+)["”]', claim)
    if not phrases:
        return True
    normalized = [" ".join(quote.casefold().split()) for quote in quotes]
    for phrase in phrases:
        literal = " ".join(phrase.casefold().split())
        pattern = re.compile(r"(?<!\w)" + re.escape(literal) + r"(?!\w)")
        if not literal or not any(pattern.search(quote) for quote in normalized):
            return False
    return True


_SHORT_FIELD = re.compile(r"([^\W\d_][\w /().&-]{0,79})\s*:\s*(?!//)(\S.{0,199})")
_RECORD_SCOPE = re.compile(
    r"(?:(?:record|document|entry|data|page|report|source|listing|item|information|publication) "
    r")?(?:status|state|quality|validity|accuracy|reliability|verification|integrity|warning|notice|disclaimer)s?"
)
_ADVERSE_FIELD = re.compile(
    r"\b(?:withdrawn|void(?:ed)?|invalid(?:ated)?|revoked|retracted|uncertain|unconfirmed|unverified|"
    r"erroneous|wrong|errata|incorrect|false|inaccurate|disputed|questionable|missing|unreliable|"
    r"deprecated|superseded|replaced|provisional|outdated|obsolete|expired|rejected|cancelled|canceled|"
    r"discard(?:ed)?|ignore(?:d)?|misprint(?:ed)?|in error|no longer|instead of|rather than|do not use|"
    r"erratum|errors?|replac(?:e[sd]?|ing)|delet(?:e[sd]?|ing)|remov(?:e[sd]?|ing)|retired|"
    r"placeholders?|dummy|incomplete|prohibited|unassigned|supersedes?)\b"
)


def _field_text(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


_DATE_ORDER = {"previous": -1, "prior": -1, "preceding": -1, "earlier": -1, "current": 0,
               "following": 1, "subsequent": 1, "next": 1, "later": 1}
_MONTHS = {form: number for number, name in enumerate(
    "january february march april may june july august september october november december".split(), 1)
    for form in (name, name[:3])}
_MONTHS["sept"] = 9
_NAMED_DAY = re.compile(r"(?:([0-9]{1,2}) ([a-z]{3,9})\.?|([a-z]{3,9})\.? ([0-9]{1,2})),? ([0-9]{4})")


def _calendar_day_text(value):
    """Normalize explicit days without guessing a locale or numeric component order."""
    value = value.removesuffix(".")
    if ISO_DATE.fullmatch(value):
        return value
    match = _NAMED_DAY.fullmatch(value)
    if not match or not (month := _MONTHS.get(match[2] or match[3])):
        return None
    return f"{match[5]}-{month:02d}-{int(match[1] or match[4]):02d}"


_WEEKDAY = re.compile(r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun|week)days?|weekends?|daily|every day)\b")
_CLOCK = re.compile(r"\b(?:[01]?\d:[0-5]\d|2[0-3]:[0-5]\d|(?:0?[1-9]|1[0-2])\s*[ap]\.?m|noon|midnight)\b")
_MONTH = re.compile(r"\b(?:" + "|".join(_MONTHS) + r")\b")


def event_precision(text, kind):
    """Check the requested calendar unit on an already matched event statement."""
    text = _field_text(text)
    if kind == "time":
        return bool(_CLOCK.search(text))
    if kind == "day":
        return bool(_WEEKDAY.search(text))
    if kind not in {"date", "month", "year"}:
        return True
    # Calendar validity is distinct from publication time. A scheduled
    # event can legitimately have a future date.
    explicit = False
    for pattern in (ISO_DATE, _NAMED_DAY):
        for match in pattern.finditer(text):
            if day := _calendar_day_text(match[0]):
                try:
                    date.fromisoformat(day)
                except ValueError:
                    return False
                explicit = True
    if explicit:
        return True
    if kind == "year":
        return bool(re.search(r"(?<![\w£€$₦.])[12]\d{3}\b", text))
    if kind == "month":
        return bool(_MONTH.search(text))
    return False


class _CalendarField(NamedTuple):
    event: tuple[str, ...]
    explicit: bool
    position: int
    day: date | None


def _calendar_field(quote):
    if not isinstance(quote, str) or len(quote) > 300:
        return None
    field = _SHORT_FIELD.fullmatch(_field_text(quote))
    if not field or not (value := _calendar_day_text(field[2])):
        return None
    words = re.findall(r"[^\W_]+|[/&]+", field[1])
    position = _DATE_ORDER[words.pop(0)] if words and words[0] in _DATE_ORDER else None
    if words[:2] == ["date", "of"]:
        words = words[3:] if words[2:3] == ["the"] else words[2:]
        explicit = True
        if position is None and words and words[0] in _DATE_ORDER:
            position = _DATE_ORDER[words.pop(0)]
    else:
        explicit = words[-1:] == ["date"]
        if explicit:
            words.pop()
    if (not words and not explicit) or (words and words[0] in _DATE_ORDER):
        return None
    try:
        # An event can be scheduled in the future. Publication recency
        # rules and the local clock do not establish calendar validity.
        day = date.fromisoformat(value)
    except ValueError:
        day = None
    return _CalendarField(tuple(words), explicit, position or 0, day)


def invalid_calendar_field(quote):
    field = _calendar_field(quote)
    return bool(field and field.explicit and field.day is None)


def ordered_field_dates(quote, other):
    """Compare dates for one named event. Return None when no order is stated."""
    a, b = _calendar_field(quote), _calendar_field(other)
    if (not a or not b or not a.event or not (a.explicit or b.explicit)
            or a.event != b.event or a.position == b.position):
        return None
    if a.day is None or b.day is None:
        return False
    # Day resolution alone cannot order two events within the same day.
    return a.day <= b.day if a.position < b.position else b.day <= a.day


def adjacent_field_conflict(quote: str, other: str) -> bool:
    """Veto a short field when an adjacent fact invalidates it or its record.

    Callers must establish the same subject, observation and source first.
    A negative statement about a different attribute is not record-wide.
    Lack of a veto never proves support.
    """
    if not isinstance(quote, str) or not isinstance(other, str) or len(quote) > 300 or len(other) > 1000:
        return False

    target = _SHORT_FIELD.fullmatch(_field_text(quote))
    if not target:
        return False
    row = _field_text(other)
    if not row or row == target[0]:
        return False
    field, value = target[1].strip(), target[2]
    if _calendar_day_text(value) and ordered_field_dates(quote, other) is False:
        return True
    key, sep, description = row.partition(":")
    key = " ".join(re.findall(r"[^\W_]+", key))
    description = description.strip() if sep else row
    if re.fullmatch(r"(?:record |document |field |data )?(?:corrections?|errata|erratum|retractions?|amendments?)", key):
        return description.strip(" .") not in {"none", "no", "n/a", "0", "not applicable"}
    # A scoped counterstatement can refer to the label, the literal value
    # or the whole record. Keep unrelated statuses outside this decision.
    names_field = re.search(r"(?<!\w)" + re.escape(field) + r"(?!\w)", row)
    names_value = re.search(r"(?<![\w.-])" + re.escape(value) + r"(?![\w-]|\.\d)", description)
    if len(value) < 3 and names_value:
        # Short numbers and initials recur in unrelated attributes.
        # Bind them through an explicit reference to a value or change.
        before, after = description[:names_value.start()], description[names_value.end():]
        names_value = (re.search(r"\b(?:value|entry|code|number|replaces?|instead of|discard|ignore)\s*$", before)
                       or re.match(r"\s+(?:was|is|has been|must be|should be)\s+", after))
    status = _RECORD_SCOPE.fullmatch(key) if sep else None
    if not names_field and re.search(r"\b(?:note|comment|notice|remark|warning)\b", key):
        tokens = set(re.findall(r"\w+", field))
        names_field = bool(tokens and tokens <= set(re.findall(r"\w+", row)))
    record = re.search(r"\b(?:record|document|entry|data|report|publication|listing|source)\b", row)
    if not (names_field or names_value or status or record):
        return False
    if status and description.strip(" .") in {"0", "no", "low", "unknown", "failed"}:
        return True
    return bool(_ADVERSE_FIELD.search(row)
                or qualifiers(description).intersection({"negated", "conditional", "prospective", "historical"}))
