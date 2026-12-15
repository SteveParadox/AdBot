"""Conservative publication-date and numerical corroboration primitives.

A recent publication is not proof that the events it describes are recent.
All date observations are publisher declarations, not independent validation.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from time import time

WINDOWS = {"day": 1, "week": 7, "month": 30, "year": 365}
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}(?:$|T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?)$")
ISO_DATE = re.compile(r"(?<![\w\d])\d{4}-\d{2}-\d{2}(?![\d-])")
VERSION = re.compile(r"(?<![\d.])\d+(?:\.\d+){2,}(?![\d.])")
UNITS = (
    r"percentage points?|percent(?:age)?|%|bps|basis points?|"
    r"usd|ngn|eur|gbp|cad|aud|jpy|inr|zar|naira|dollars?|euros?|pounds?|"
    r"gb|tb|mb|kb|gib|tib|mib|kwh|mwh|kw|mw|watts?|w|"
    r"ghz|mhz|khz|hz|kg|mg|km|cm|mm|metres?|meters?|miles?|"
    r"milliseconds?|ms|seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
    r"million|billion|trillion|thousand"
)
NUMBER = re.compile(
    r"(?<![\w.,])(?P<sign>[+\-−])?\s*(?P<symbol>₦|€|£|\$)?\s*"
    r"(?P<currency>USD|NGN|EUR|GBP|CAD|AUD|JPY|INR|ZAR)?\s*"
    r"(?P<value>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d.,]\d)"
    r"(?:\s*(?P<scale>thousand|million|billion|trillion)\b)?"
    r"(?:\s*(?P<unit>" + UNITS + r")(?=\b|(?<=%)))?", re.I
)
CURRENCIES = {"₦": "NGN", "€": "EUR", "£": "GBP", "$": "$",
              "naira": "NGN", "dollar": "$", "dollars": "$", "euro": "EUR", "euros": "EUR",
              "pound": "GBP", "pounds": "GBP"}
SCALE = {"thousand": 1000, "million": 1000000, "billion": 1000000000, "trillion": 1000000000000}
ALIASES = {"percent": "%", "percentage": "%", "percentage point": "pp", "percentage points": "pp",
           "basis point": "bps", "basis points": "bps", "watts": "w", "watt": "w",
           "milliseconds": "ms", "millisecond": "ms", "seconds": "second", "minutes": "minute",
           "hours": "hour", "days": "day", "weeks": "week", "months": "month", "years": "year",
           "metres": "m", "metre": "m", "meters": "m", "meter": "m", "miles": "mile"}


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


def quantities(text):
    """Normalize exact numerical observations, not arbitrary calculations."""
    text = str(text).replace("\u00a0", " ").replace("\u202f", " ")
    found = set()
    # ISO dates and dotted software versions cannot be decomposed into
    # independent numbers that happen to match unrelated facts.
    for pattern, kind in ((ISO_DATE, "date"), (VERSION, "version")):
        for match in pattern.finditer(text):
            found.add((kind, match.group()))
        text = pattern.sub(" ", text)
    # Preserve ranges as two positive endpoints rather than a negative second
    # value. Explicit standalone minus signs remain meaningful.
    text = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " to ", text)
    for match in NUMBER.finditer(text):
        try:
            value = Decimal(match["value"].replace(",", ""))
            if match["sign"] in {"-", "−"}:
                value = -value
            value *= SCALE.get((match["scale"] or "").casefold(), 1)
        except InvalidOperation:
            continue
        raw_unit = match["unit"] or ""
        # A lowercase milli prefix is distinct from uppercase mega.
        unit = raw_unit if raw_unit in {"mW", "mWh", "mHz"} else raw_unit.casefold()
        if unit in SCALE:
            value *= SCALE[unit]
            unit = ""
        prefix = (match["currency"] or "").upper() or CURRENCIES.get(match["symbol"], "")
        suffix = CURRENCIES.get(unit, unit.upper() if unit.upper() in
                                {"USD", "NGN", "EUR", "GBP", "CAD", "AUD", "JPY", "INR", "ZAR"}
                                else "")
        if prefix and suffix and prefix != suffix:
            found.add(("ambiguous_currency", value))
            continue
        unit = prefix or suffix or ALIASES.get(unit, unit)
        found.add((unit, value))
    return found


def numerical_support(claim, quotes):
    expected = quantities(claim)
    observed = set()
    for quote in quotes:
        # Structured evidence is parsed, not treated as arbitrary JSON
        # punctuation. Bind retailer price to its declared currency.
        try:
            data = json.loads(quote) if quote.startswith("{") else None
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict):
            offer = data.get("offer")
            if isinstance(offer, dict):
                price, currency = offer.get("price"), offer.get("priceCurrency")
                if isinstance(price, str) and isinstance(currency, str) and currency:
                    observed.update(quantities(currency + " " + price))
                data = {**data, "offer": {k: v for k, v in offer.items()
                                           if k not in {"price", "priceCurrency"}}}
            stack = [data]
            while stack:
                value = stack.pop()
                if isinstance(value, dict):
                    stack.extend(value.values())
                elif isinstance(value, list):
                    stack.extend(value)
                elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                    observed.update(quantities(str(value)))
        else:
            observed.update(quantities(quote))
    return expected <= observed

def quoted_support(claim, quotes):
    # Require literal support for explicitly quoted multiword phrases;
    # single-word emphasis and apostrophes are not treated as quotations.
    normalized = [" ".join(quote.casefold().split()) for quote in quotes]
    phrases = re.findall(r'["“]([^"”\n]{3,240})["”]', claim)
    return all(any(" ".join(phrase.casefold().split()) in quote for quote in normalized)
               for phrase in phrases if len(phrase.split()) > 1)

