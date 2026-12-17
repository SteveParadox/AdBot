"""Exact, bounded direct answers. Only whole questions in the grammar qualify."""

import re
from datetime import date, datetime, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .algebra import NUMBER as _NUMBER, arithmetic, constraints

_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_ZONE = r"(?:UTC|[A-Za-z_]+(?:/[A-Za-z_+-]+){1,2})"


def _result(method, answer, *, resolved=True):
    return {"method": method, "version": 1, "answer": str(answer),
            "status": "computed" if resolved else "unresolved"}


def solve(question: str):
    """No external facts or current-time assumptions. Abstain outside the supported grammar."""
    text = question.strip().removesuffix("?").strip()
    if len(text) > 256:
        return None
    try:
        if match := re.fullmatch(rf"(?:how many )?days between ({_DAY}) and ({_DAY})", text, re.I):
            start, end = map(date.fromisoformat, match.groups())
            return _result("elapsed_days", f"{abs((end - start).days)} days (elapsed calendar days).")
        if match := re.fullmatch(rf"(?i:convert) ({_DAY} [0-9]{{2}}:[0-9]{{2}}) ({_ZONE}) to ({_ZONE})", text):
            local = datetime.fromisoformat(match[1])
            source, target = ZoneInfo(match[2]), ZoneInfo(match[3])
            instants = {local.replace(tzinfo=source, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
            valid = [t for t in instants if t.astimezone(source).replace(tzinfo=None) == local]
            if len(valid) != 1:
                return _result("zone_conversion", "Local time is missing or ambiguous. Specify a UTC instant.",
                               resolved=False)
            return _result("zone_conversion", valid[0].astimezone(target).isoformat() + " " + target.key)
        lower = text.lower()
        if linear := constraints(lower):
            return _result(*linear)
        if match := re.fullmatch(rf"(?:what is |calculate )?({_NUMBER})% of ({_NUMBER})", lower):
            return _result("percentage", Fraction(match[1]) * Fraction(match[2]) / 100)
        if match := re.fullmatch(rf"what if ({_NUMBER}) (increases|decreases) by ({_NUMBER})%", lower):
            direction = 1 if match[2] == "increases" else -1
            return _result("percentage_scenario", Fraction(match[1]) * (1 + direction * Fraction(match[3]) / 100))
        if match := re.fullmatch(r"(?:calculate|what is|compute) (.+)", lower):
            return _result("rational_arithmetic", arithmetic(match[1]))
    except ZeroDivisionError:
        return _result("undefined", "Division by zero is undefined.", resolved=False)
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        pass
    return None
