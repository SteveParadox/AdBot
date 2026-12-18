"""Bounded direct answers. Only whole questions in the grammar qualify."""

import re
from zoneinfo import ZoneInfoNotFoundError

from .algebra import arithmetic, constraints
from .calculation import result
from .calendar_math import calendar_math
from .geometry import geometry
from .logic import logic
from .quantities import quantities


_DATE_LIKE = re.compile(
    r"(?:[0-9]{4}([/-])[0-9]{1,2}\1[0-9]{1,2}|[0-9]{1,2}([/-])[0-9]{1,2}\2(?:[0-9]{2}|[0-9]{4}))"
)


def solve(question: str):
    """No external facts or current-time assumptions. Abstain outside the supported grammar."""
    text = question.strip().removesuffix("?").strip()
    if len(text) > 256:
        return None
    try:
        lower = text.lower()
        if inference := logic(text):
            return inference
        if lower.startswith("solve "):
            if linear := constraints(text):
                return result(*linear)
            return None
        if timestamp := calendar_math(text):
            return timestamp
        if spatial := geometry(text):
            return spatial
        if measured := quantities(text):
            return measured
        if match := re.fullmatch(r"(?:calculate|what is|compute) (.+)", lower):
            # A date-shaped input is ambiguous without an arithmetic directive.
            if lower.startswith("what is ") and _DATE_LIKE.fullmatch(match[1]):
                return None
            return result("rational_arithmetic", arithmetic(match[1]))
    except ZeroDivisionError:
        return result("undefined", "Division by zero is undefined.", resolved=False)
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        pass
    return None
