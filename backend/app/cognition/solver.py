"""Exact, bounded direct answers. Only whole questions in the grammar qualify."""

import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .algebra import arithmetic, constraints
from .calculation import result
from .quantities import quantities

_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_ZONE = r"(?:UTC|[A-Za-z_]+(?:/[A-Za-z_+-]+){1,2})"


def solve(question: str):
    """No external facts or current-time assumptions. Abstain outside the supported grammar."""
    text = question.strip().removesuffix("?").strip()
    if len(text) > 256:
        return None
    try:
        if match := re.fullmatch(rf"(?:how many )?days between ({_DAY}) and ({_DAY})", text, re.I):
            start, end = map(date.fromisoformat, match.groups())
            return result("elapsed_days", f"{abs((end - start).days)} days (elapsed calendar days).")
        if match := re.fullmatch(rf"(?i:convert) ({_DAY} [0-9]{{2}}:[0-9]{{2}}) ({_ZONE}) to ({_ZONE})", text):
            local = datetime.fromisoformat(match[1])
            source, target = ZoneInfo(match[2]), ZoneInfo(match[3])
            instants = {local.replace(tzinfo=source, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
            valid = [t for t in instants if t.astimezone(source).replace(tzinfo=None) == local]
            if len(valid) != 1:
                return result("zone_conversion", "Local time is missing or ambiguous. Specify a UTC instant.",
                               resolved=False)
            return result("zone_conversion", valid[0].astimezone(target).isoformat() + " " + target.key)
        lower = text.lower()
        if linear := constraints(lower):
            return result(*linear)
        if measured := quantities(text):
            return measured
        if match := re.fullmatch(r"(?:calculate|what is|compute) (.+)", lower):
            return result("rational_arithmetic", arithmetic(match[1]))
    except ZeroDivisionError:
        return result("undefined", "Division by zero is undefined.", resolved=False)
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        pass
    return None
