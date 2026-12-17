"""Conservative scope checks for observed passages, independent of search hints."""

from datetime import date
import re

from .evidence import COUNTRY_NAMES, COUNTRY_PATTERN
from .integrity import PERIOD
from .ranking import tokens
from .statements import statements


_LOCATION = re.compile(r"\b(?:in|within|across|from|residents of)\s+(?:the\s+)?$", re.I)
_WHEN = re.compile(r"\b(?:in|during|on|as of|year)\s+$", re.I)
_LIST = re.compile(r"\s*(?:,\s*(?:and\s+)?|(?:and|&)\s+)(?:(?:in|during|across|within)\s+)?(?:the\s+)?", re.I)
_EXCLUDED = re.compile(r"\b(?:outside(?: of)?|except(?: for)?|excluding)\s+(?:the\s+)?$", re.I)
_BEFORE = re.compile(r"\b(?:before|prior to|earlier than)\s+$", re.I)
_AFTER = re.compile(r"\b(?:after|later than)\s+$", re.I)
_FRAME = {"verify", "confirm", "research", "deep", "recent", "report", "summarize", "give", "please",
          "describe", "across", "during", "within", "year", "resident", "residents", "compare",
          "before", "after", "prior", "earlier", "later", "than"}


def _focus(text):
    return {term.removesuffix("s") for term in tokens(text) if len(term) >= 3 and term not in _FRAME and term.isalpha()}


def _covers_period(requested, observed):
    relation, _, target = requested.rpartition(" ")
    constraint, _, stamp = observed.rpartition(" ")
    try:
        for value in (target, stamp):
            if len(value) != 4:
                date.fromisoformat(value)
    except ValueError:
        return False
    if constraint:
        return requested == observed
    if not relation:
        return stamp == target or stamp[:4] == target
    # Compare only at the precision both sides actually establish.
    # A year alone cannot resolve a cutoff within that year.
    n = min(len(stamp), len(target))
    return stamp[:n] < target[:n] if relation == "before" else stamp[:n] > target[:n]


def _frames(text, *, request=False):
    """Group explicit lists and keep separate time/place pairs apart.

    Both orders occur in natural language. A country list next to a year
    shares the year, while separately dated countries keep their own dates.
    """
    spans = [(m.start(), m.end(), "place", COUNTRY_NAMES[m[0].casefold()]) for m in COUNTRY_PATTERN.finditer(text)]
    spans.extend((m.start(), m.end(), "time", m[0]) for m in PERIOD.finditer(text))
    groups = []
    previous = 0
    for start, end, kind, value in sorted(spans):
        continuation = bool(groups) and groups[-1][0] == kind and _LIST.fullmatch(text[previous:start])
        prefix = text[max(0, start - 48):start]
        if kind == "time" and _BEFORE.search(prefix):
            value = "before " + value
        elif kind == "time" and _AFTER.search(prefix):
            value = "after " + value
        elif request and not continuation and not (_LOCATION if kind == "place" else _WHEN).search(prefix):
            continue
        if not continuation:
            groups.append((kind, set()))
        # Keep an empty group as a boundary. Dropping an excluded date
        # entirely could attach the next date to the wrong place.
        if (not continuation or groups[-1][1]) and not _EXCLUDED.search(prefix):
            groups[-1][1].add(value)
        previous = end
    pairs = []
    position = 0
    while position < len(groups):
        kind, values = groups[position]
        position += 1
        other = set()
        if position < len(groups) and groups[position][0] != kind:
            other = groups[position][1]
            position += 1
        pairs.append((values, other) if kind == "place" else (other, values))
    return pairs


def checks(question, records, *, require_topic=False):
    """Check explicit country and event dates against actual cited statements.

    A country parameter is a search hint. Publication dates, titles and site
    domains cannot establish the time or place of the work being described.
    """
    required = {(country, date) for countries, periods in _frames(question, request=True)
                for country in countries or {""} for date in periods or {""}}
    if not required and not require_topic:
        return []
    focus = _focus(COUNTRY_PATTERN.sub(" ", question))
    if not focus and not required:
        return []
    targets = sorted(required) or [("", "")]
    rows = [{"country": code, "period": when, "evidence": []} for code, when in targets[:12]]
    if len(targets) > len(rows):
        rows.append({"unassessed": len(targets) - len(rows), "evidence": []})
    for identifier, record in records.items():
        for statement in statements(record["quote"]):
            if focus and not focus & _focus(statement):
                continue
            frames = _frames(statement) if required else []
            for row in rows:
                if row.get("unassessed") or len(row["evidence"]) >= 4 or identifier in row["evidence"]:
                    continue
                place, period = row["country"], row["period"]
                if not required or any((not place or place in places)
                                       and (not period or any(_covers_period(period, stamp) for stamp in dates))
                                       for places, dates in frames):
                    row["evidence"].append(identifier)
    return rows
