"""Conservative scope checks for observed passages, independent of search hints."""

import re

from .evidence import COUNTRY_NAMES, COUNTRY_PATTERN
from .integrity import PERIOD
from .ranking import tokens
from .statements import statements


_LOCATION = re.compile(r"\b(?:in|within|across|from|residents of)\s+(?:the\s+)?$", re.I)
_WHEN = re.compile(r"\b(?:in|during|on|as of|year)\s+$", re.I)
_FRAME = {"verify", "confirm", "research", "deep", "recent", "report", "summarize", "give", "please",
          "describe", "across", "during", "within", "year", "resident", "residents", "compare"}


def _focus(text):
    return {term.removesuffix("s") for term in tokens(text) if len(term) >= 3 and term not in _FRAME and term.isalpha()}


def checks(question, records, *, require_topic=False):
    """Check explicit country and event dates against actual cited statements.

    A country parameter is a search hint. Publication dates, titles and site
    domains cannot establish the time or place of the work being described.
    """
    countries = {COUNTRY_NAMES[match[0].casefold()] for match in COUNTRY_PATTERN.finditer(question)
                 if _LOCATION.search(question[:match.start()])}
    periods = {match[0] for match in PERIOD.finditer(question) if _WHEN.search(question[:match.start()])}
    if not countries and not periods and not require_topic:
        return []
    required = [(code, "") for code in sorted(countries)] + [("", when) for when in sorted(periods)]
    if len(countries) == len(periods) == 1:
        required = [(next(iter(countries)), next(iter(periods)))]
    if not required:
        required = [("", "")]
    focus = _focus(COUNTRY_PATTERN.sub(" ", question))
    if not focus and not countries and not periods:
        return []
    rows = [{"country": code, "period": when, "evidence": []} for code, when in required[:12]]
    if len(required) > len(rows):
        rows.append({"unassessed": len(required) - len(rows), "evidence": []})
    for identifier, record in records.items():
        for statement in statements(record["quote"]):
            if focus and not focus & _focus(statement):
                continue
            places = ({COUNTRY_NAMES[m[0].casefold()] for m in COUNTRY_PATTERN.finditer(statement)}
                      if countries else set())
            dates = PERIOD.findall(statement) if periods else ()
            for row in rows:
                if row.get("unassessed") or len(row["evidence"]) >= 4 or identifier in row["evidence"]:
                    continue
                if row["country"] and row["country"] not in places:
                    continue
                if row["period"] and not any(date == row["period"] or date[:4] == row["period"] for date in dates):
                    continue
                row["evidence"].append(identifier)
    return rows
