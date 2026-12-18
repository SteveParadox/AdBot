"""Civil calendar calculations, with elapsed durations evaluated only in UTC."""

from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
import re
from zoneinfo import ZoneInfo

from .calculation import result


_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
# Python models POSIX instants. Reject noncanonical trees, including
# leap-second-aware zone files that would be interpreted on the wrong scale.
_ZONE = r"(?!right/|posix/)(?:UTC|[A-Za-z_]+(?:/[A-Za-z0-9_+-]+){1,2})"
_LOCAL = rf"({_DAY} [0-9]{{2}}:[0-9]{{2}}) ({_ZONE})"
_AMBIGUOUS = "Local time is missing or ambiguous. Specify a UTC instant."
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_SECONDS = {"hour": 3600, "minute": 60, "second": 1}
_CONVERT = re.compile(rf"(?i:convert) {_LOCAL} (?i:to) ({_ZONE})", re.ASCII)
_INTERVAL = re.compile(rf"how many (hours|minutes|seconds) elapsed between {_LOCAL} and {_LOCAL}", re.I | re.ASCII)
_OFFSET = re.compile(rf"what time is ([0-9]{{1,7}}) elapsed (hours?|minutes?|seconds?) (before|after) {_LOCAL}", re.I | re.ASCII)


def _instant(stamp, source):
    local = datetime.fromisoformat(stamp)
    instants = {local.replace(tzinfo=source, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
    valid = [t for t in instants if t.astimezone(source).replace(tzinfo=None) == local]
    return valid[0] if len(valid) == 1 else None


def _render(instant, target):
    return instant.astimezone(target).isoformat() + " " + target.key


def calendar_math(text):
    if match := _CONVERT.fullmatch(text):
        source, target = ZoneInfo(match[2]), ZoneInfo(match[3])
        instant = _instant(match[1], source)
        if instant is None:
            return result("zone_conversion", _AMBIGUOUS, resolved=False)
        return result("zone_conversion", _render(instant, target))
    if match := _INTERVAL.fullmatch(text):
        unit = match[1].lower().removesuffix("s")
        start = _instant(match[2], ZoneInfo(match[3]))
        end = _instant(match[4], ZoneInfo(match[5]))
        if start is None or end is None:
            return result("elapsed_time", _AMBIGUOUS, resolved=False)
        span = abs(end - start)
        value = Fraction(span.days * 86400 + span.seconds, _SECONDS[unit])
        return result("elapsed_time", f"{value} {unit}{'' if value == 1 else 's'}.")
    if match := _OFFSET.fullmatch(text):
        seconds = int(match[1]) * _SECONDS[match[2].lower().removesuffix("s")]
        zone = ZoneInfo(match[5])
        instant = _instant(match[4], zone)
        if instant is None:
            return result("elapsed_offset", _AMBIGUOUS, resolved=False)
        shifted = instant + timedelta(seconds=-seconds if match[3].lower() == "before" else seconds)
        return result("elapsed_offset", _render(shifted, zone))
    if match := re.fullmatch(rf"(?:how many )?days between ({_DAY}) and ({_DAY})", text, re.I):
        start, end = map(date.fromisoformat, match.groups())
        return result("elapsed_days", f"{abs((end - start).days)} days (elapsed calendar days).")
    if match := re.fullmatch(rf"what (?:weekday|day of the week) is ({_DAY})", text, re.I):
        return result("weekday", _WEEKDAYS[date.fromisoformat(match[1]).weekday()])
    if match := re.fullmatch(rf"what date is ([0-9]{{1,7}}) (?:calendar )?days? (before|after) ({_DAY})", text, re.I):
        sign = -1 if match[2].lower() == "before" else 1
        return result("calendar_offset", date.fromisoformat(match[3]) + timedelta(days=sign * int(match[1])))
    if match := re.fullmatch(rf"how many weekdays (?:are there )?from ({_DAY}) through ({_DAY})", text, re.I):
        start, end = map(date.fromisoformat, match.groups())
        if end < start:
            return None
        weeks, remainder = divmod((end - start).days + 1, 7)
        days = 5 * weeks + sum((start.weekday() + i) % 7 < 5 for i in range(remainder))
        return result("weekdays_inclusive", f"{days} weekday{'' if days == 1 else 's'} (Monday to Friday, inclusive).")
    return None
