"""Bind explicit observation windows separately from dates inside entity names."""
from datetime import date
import re


# English month names are independent of the worker's locale.
_MONTHS = {month: number for number, month in enumerate(
    "january february march april may june july august september october november december".split(), start=1)}
_MONTH = "(?:" + "|".join(_MONTHS) + ")"
_STAMP = (rf"(?:\d{{4}}(?:-\d\d(?:-\d\d)?)?|q[1-4] \d{{4}}|{_MONTH} (?:\d{{1,2}},? )?\d{{4}}|"
          rf"\d{{1,2}} {_MONTH} \d{{4}})\b")
WINDOW_PATTERN = (
    rf"\b(in|on|during|as of|from|between) ({_STAMP})"
    rf"(?:( through | to | and | *[-–—] *)({_STAMP}))?"
)
ATTRIBUTION = r"according to|based on|as reported by|using|from|in|on"
_SOURCE = rf"(?:{ATTRIBUTION}) [^,?!;]{{1,140}}"
_WITH_SOURCE = re.compile(
    rf"(?:(?P<first>{WINDOW_PATTERN}), (?P<right>{_SOURCE})|"
    rf"(?P<left>{_SOURCE}), (?P<last>{WINDOW_PATTERN}))", re.I,
)
_PHRASE = re.compile(WINDOW_PATTERN, re.I)
_UNRESOLVED = re.compile(
    r"(?:in|by|on|as of|during|for|from|through|before|after|between|at|since|until) "
    r"[^?!;]{0,48}\b\d{4}\b", re.I,
)


def _stamp(text):
    text = text.casefold().replace(",", "")
    parts = text.split()
    if len(parts) == 1:
        if len(text) == 10:
            return date.fromisoformat(text).isoformat()
        if len(text) == 7:
            return date.fromisoformat(text + "-01").isoformat()[:7]
        return date(int(text), 1, 1).isoformat()[:4]
    year = int(parts[-1])
    if parts[0].startswith("q"):
        return f"{year:04d}-{parts[0].upper()}"
    if len(parts) == 2:
        return date(year, _MONTHS[parts[0]], 1).isoformat()[:7]
    month, day = parts[:2]
    if month.isdigit():
        month, day = day, month
    return date(year, _MONTHS[month], int(day)).isoformat()


def _key(match):
    kind, first, link, last = match.groups()
    kind = kind.casefold()
    try:
        start = _stamp(first)
        end = _stamp(last) if last else None
    except (ValueError, KeyError):
        return None
    if end:
        if (kind == "between") != (link.strip().casefold() == "and"):
            return None
        if len(start) != len(end) or ("Q" in start) != ("Q" in end) or start > end:
            return None
        return f"{start}..{end}"
    if kind in {"from", "between"}:
        return None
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
        if window != "":
            return None, text
        if not before and after and after[0] not in " ,.!?;":
            continue
        window = _key(match)
        body = before.rstrip(",") + after.lstrip(" ,")
    if window and _PHRASE.match(body):
        return None, text
    if window == "":
        intro, comma, remainder = text.partition(",")
        if comma and _UNRESOLVED.fullmatch(intro):
            return None, remainder.lstrip()
    return window, body


def question_clauses(parts):
    """Keep the period even when a separate source precedes or follows it.

    The source verifier receives the unmodified task and checks that
    publication independently. Its name cannot count as a temporal fact.
    """
    result = []
    for part in parts:
        if result and (pair := _WITH_SOURCE.fullmatch(result[-1])):
            if _PHRASE.fullmatch(pair["left"] or pair["right"]):
                result[-1] += ", " + part  # Two conflicting periods remain visible.
                continue
            result[-1] = pair["first"] or pair["last"]
        if result and (_PHRASE.fullmatch(result[-1]) or _UNRESOLVED.fullmatch(result[-1])):
            result[-1] += ", " + part
        else:
            result.append(part)
    return result


def calendar_adjunct(text):
    """A delimited window with no count noun, such as 'from 2010 to 2020,'."""
    match = _PHRASE.match(text)
    return bool(match and _key(match) and not text[match.end():].lstrip()[:1].isalnum())
