"""Bounded direct answers. Only whole questions in the grammar qualify."""

import re
from zoneinfo import ZoneInfoNotFoundError

from .algebra import arithmetic, constraints
from .calculation import result
from .calendar_math import calendar_math
from .geometry import geometry
from .logic import logic
from .quantities import quantities


def solve(question: str):
    """No external facts or current-time assumptions. Abstain outside the supported grammar."""
    text = question.strip().removesuffix("?").strip()
    if len(text) > 256:
        return None
    try:
        if timestamp := calendar_math(text):
            return timestamp
        if spatial := geometry(text):
            return spatial
        if inference := logic(text):
            return inference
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
