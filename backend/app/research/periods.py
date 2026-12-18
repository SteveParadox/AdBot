"""Bind one explicit observation window, separately from dates inside entity names."""
from datetime import date
import re

from .integrity import PERIOD


# Boundaries are part of the grammar. A printed edition or number inside
# a product title is not an independent statement of its validity.
_PHRASE = re.compile(
    rf"\b(?P<kind>in|on|during|as of|from|between) (?P<start>{PERIOD.pattern})"
    rf"(?: (?P<link>through|to|and) (?P<end>{PERIOD.pattern}))?", re.I,
)


def _key(match):
    kind = match["kind"].casefold()
    start, end = match["start"], match["end"]
    if (kind in {"from", "between"}) != bool(end):
        return None
    if end:
        if (kind == "between") != (match["link"].casefold() == "and"):
            return None
        if len(start) != len(end) or start > end:
            return None
    for stamp in (start, end):
        if stamp and len(stamp) > 4:
            try:
                date.fromisoformat(stamp)
            except ValueError:
                return None
    if end:
        return f"{start}..{end}"
    return f"as of {start}" if kind == "as of" else start


def observation_window(text):
    """Return (key, remainder). None means invalid, empty means unspecified.

    Only an explicit leading or trailing adjunct can bind a whole clause.
    Ranges must describe one period, without pooling separate observations.
    The remainder is for parsing only. Citations retain the original span.
    """
    window = ""
    body = text
    for match in _PHRASE.finditer(text):
        before, after = text[:match.start()].strip(), text[match.end():]
        if before and after.strip(" .?!,;"):
            continue
        if window or window is None:
            return None, text
        if not before and after and after[0] not in " ,.!?;":
            continue
        window = _key(match)
        body = before.rstrip(",") + after.lstrip(" ,")
    return window, body


def question_clauses(parts):
    """Keep the prefix that a comma splitter detached from its question."""
    result = []
    for part in parts:
        if result and _PHRASE.fullmatch(result[-1]):
            result[-1] += ", " + part
        else:
            result.append(part)
    return result
