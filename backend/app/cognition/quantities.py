"""Exact measurements and counterfactuals from explicitly supplied quantities."""

from dataclasses import dataclass
from fractions import Fraction
import re
from statistics import median

from .calculation import NUMBER, bounded, result


@dataclass(frozen=True, slots=True)
class _Unit:
    dimension: str
    scale: Fraction
    offset: Fraction = Fraction(0)

    def base(self, value):
        amount = value * self.scale + self.offset
        if self.dimension == "temperature" and amount < 0:
            raise ValueError
        return amount


# SI symbols are case-sensitive. Unit names and plurals are separate aliases.
_UNITS = {
    "": _Unit("scalar", Fraction(1)), "%": _Unit("scalar", Fraction(1, 100)),
    "mm": _Unit("length", Fraction(1, 1000)), "cm": _Unit("length", Fraction(1, 100)),
    "m": _Unit("length", Fraction(1)), "km": _Unit("length", Fraction(1000)),
    "mg": _Unit("mass", Fraction(1, 1000)), "g": _Unit("mass", Fraction(1)), "kg": _Unit("mass", Fraction(1000)),
    "ms": _Unit("time", Fraction(1, 1000)), "s": _Unit("time", Fraction(1)), "min": _Unit("time", Fraction(60)),
    "h": _Unit("time", Fraction(3600)), "mL": _Unit("volume", Fraction(1, 1000)), "L": _Unit("volume", Fraction(1)),
    "K": _Unit("temperature", Fraction(1)), "°C": _Unit("temperature", Fraction(1), Fraction(27315, 100)),
    "°F": _Unit("temperature", Fraction(5, 9), Fraction(45967, 180)),
}
_NAMES = {
    "millimetre": "mm", "centimetre": "cm", "metre": "m", "kilometre": "km",
    "milligram": "mg", "gram": "g", "kilogram": "kg", "millilitre": "mL", "litre": "L",
    "millisecond": "ms", "second": "s", "minute": "min", "hour": "h",
    "kelvin": "K", "celsius": "°C", "fahrenheit": "°F",
}
_NAMES.update({key[:-2] + "er": value for key, value in _NAMES.items() if key.endswith("re")})
_NAMES.update({key + "s": value for key, value in _NAMES.items() if key not in {"celsius", "fahrenheit"}})
_AMOUNT = rf"[+-]?(?:{NUMBER}|[0-9]{{1,24}}/[1-9][0-9]{{0,23}})"
_SUFFIX = r"[°A-Za-z%]{1,16}"
_MEASURE = re.compile(rf"({_AMOUNT})(?: *({_SUFFIX}))?")
_CONVERSION = re.compile(rf"(?i:convert) (.+) (?i:to) ({_SUFFIX})", re.ASCII)
_COMPARISON = re.compile(
    r"(?i:which (is longer|is shorter|is heavier|is lighter|is larger|is smaller|is warmer|is colder|"
    r"takes less time|takes more time)),? ([^,]+) (?i:or) ([^,]+)", re.ASCII,
)
_DIRECTIONS = {
    "is longer": ("length", "time"), "is shorter": ("length", "time"),
    "is heavier": ("mass",), "is lighter": ("mass",),
    "is warmer": ("temperature",), "is colder": ("temperature",),
    "takes less time": ("time",), "takes more time": ("time",),
}


def _symbol(unit):
    if unit in _UNITS:
        return unit
    canonical = _NAMES.get(unit.lower())
    if canonical is None:
        raise ValueError
    return canonical


def _parse(text):
    match = _MEASURE.fullmatch(text)
    if not match:
        raise ValueError
    unit = _UNITS[_symbol(match[2] or "")]
    return unit.dimension, unit.base(Fraction(match[1]))


def _convert(match):
    dimension, amount = _parse(match[1])
    symbol = _symbol(match[2])
    target = _UNITS[symbol]
    if dimension != target.dimension or dimension == "scalar":
        raise ValueError
    converted = (amount - target.offset) / target.scale
    if target.base(converted) != amount:
        raise ValueError
    return result("unit_conversion", f"{converted} {symbol}")


def _compare(match):
    direction = match[1].lower()
    left_unit, left = _parse(match[2])
    right_unit, right = _parse(match[3])
    if left_unit != right_unit or (direction in _DIRECTIONS and left_unit not in _DIRECTIONS[direction]):
        raise ValueError
    if left_unit not in {"scalar", "temperature"} and min(left, right) < 0:
        raise ValueError
    smaller = direction in {"is smaller", "is lighter", "is shorter", "takes less time", "is colder"}
    answer = "Equal." if left == right else match[2] if (left < right) == smaller else match[3]
    return result("quantity_comparison", answer)


def _series(text):
    # A comma must be followed by a space to avoid treating thousands
    # separators as list boundaries.
    entries = text.split(", ")
    if not 1 <= len(entries) <= 32 or not all(re.fullmatch(_AMOUNT, entry) for entry in entries):
        raise ValueError
    return [Fraction(x) for x in entries]


def _aggregate(match):
    method = match[1]
    data, separator, weighting = match[2].partition(" with weights ")
    values = _series(data)
    if method.startswith("weighted "):
        weights = _series(weighting)
        if len(values) != len(weights) or min(weights) < 0:
            raise ValueError
    elif separator:
        raise ValueError
    elif method == "median":
        return result("median", median(values))
    else:
        weights = [1] * len(values)
    numerator, denominator = bounded([sum(v*w for v, w in zip(values, weights, strict=True)), sum(weights)])
    if not denominator:
        return result("weighted_mean", "A weighted mean needs at least one positive weight.", resolved=False)
    mean, = bounded([numerator / denominator])
    if not min(values) <= mean <= max(values):
        raise ValueError
    return result("weighted_mean" if separator else "mean", mean)


def _scenario(initial, changes):
    operations = re.split(r",? then ", changes)
    if len(operations) > 8:
        raise ValueError
    value = Fraction(initial)
    for operation in operations:
        change = re.fullmatch(rf"(increases|decreases) by ({NUMBER})%", operation)
        # A negative base gives competing interpretations of a percentage
        # increase. A single change may cross zero, but refuse to compound it.
        if not change or value < 0:
            raise ValueError
        sign = 1 if change[1] == "increases" else -1
        value, = bounded([value * (1 + sign * Fraction(change[2]) / 100)])
    return result("percentage_scenario", value)


def quantities(text):
    if match := _CONVERSION.fullmatch(text):
        return _convert(match)
    if match := _COMPARISON.fullmatch(text):
        return _compare(match)
    lower = text.lower()
    if match := re.fullmatch(r"(?:calculate|find|what is|compute) (?:the )?((?:weighted )?(?:mean|average)|median) of (.+)", lower):
        return _aggregate(match)
    if match := re.fullmatch(rf"(?:what is |calculate )?({NUMBER})% of ({NUMBER})", lower):
        return result("percentage", Fraction(match[1]) * Fraction(match[2]) / 100)
    if match := re.fullmatch(rf"what if ({NUMBER}) (.+)", lower):
        return _scenario(*match.groups())
    if match := re.fullmatch(rf"what percent(?:age)? of ({NUMBER}) is ({NUMBER})", lower):
        return result("percentage_ratio", f"{Fraction(match[2]) * 100 / Fraction(match[1])}%")
    if match := re.fullmatch(rf"(?:what is|calculate) (?:the )?percentage change from ({NUMBER}) to ({NUMBER})", lower):
        before, after = map(Fraction, match.groups())
        return result("percentage_change", f"{(after - before) * 100 / before}%")
    if match := re.fullmatch(rf"what is the original value if an? ({NUMBER})% (increase|decrease) yields ({NUMBER})", lower):
        factor = 1 + (1 if match[2] == "increase" else -1) * Fraction(match[1]) / 100
        if factor < 0:
            raise ValueError
        if not factor:
            return result("percentage_reverse", "A full reduction cannot establish the starting value.", resolved=False)
        return result("percentage_reverse", Fraction(match[3]) / factor)
    return None
