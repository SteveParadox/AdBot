"""Latitude/longitude comparisons under an explicit spherical model. No geocoding."""

from math import atan2, cos, dist, radians, sin
import re

from .calculation import result


_ANGLE = r"[+-]?[0-9]{1,3}(?:\.[0-9]{1,8})?"
_POINT = rf"\(({_ANGLE}), *({_ANGLE})\)"
_FLAGS = re.ASCII | re.I
_NEAREST = re.compile(rf"which point is closer to {_POINT} by great-circle distance, {_POINT} or {_POINT}", _FLAGS)
_POSITION = re.compile(rf"which point lies farther (north|south), {_POINT} or {_POINT}", _FLAGS)
_DISTANCE = re.compile(
    rf"(?:what is|calculate) the great-circle distance from {_POINT} to {_POINT} "
    r"on a sphere of radius ([0-9]{1,7}(?:\.[0-9]{1,6})?) km", _FLAGS,
)
_CONVENTION = "(latitude, longitude in degrees)."


def _point(lat, lon):
    lat, lon = float(lat), float(lon)
    if abs(lat) > 90 or abs(lon) > 180:
        raise ValueError
    return lat, lon


def _unit_vector(point):
    lat, lon = map(radians, point)
    return cos(lat) * cos(lon), cos(lat) * sin(lon), sin(lat)


def _separation(origin, point):
    # Half-angle formula avoids the steep slope of acos near both equal
    # and antipodal points. Longitudes wrap naturally at the antimeridian.
    a, b = _unit_vector(origin), _unit_vector(point)
    return 2 * atan2(dist(a, b), dist(a, tuple(-v for v in b)))


def geometry(text):
    if match := _DISTANCE.fullmatch(text):
        a = _point(match[1], match[2])
        b = _point(match[3], match[4])
        radius = float(match[5])
        if not radius:
            return None
        km = radius * _separation(a, b)
        return result("great_circle_distance", f"Approximately {km:.3f} km {_CONVENTION}")
    if match := _NEAREST.fullmatch(text):
        origin = _point(match[1], match[2])
        left = _separation(origin, _point(match[3], match[4]))
        right = _separation(origin, _point(match[5], match[6]))
        difference = right - left
    elif match := _POSITION.fullmatch(text):
        left = _point(match[2], match[3])[0]
        right = _point(match[4], match[5])[0]
        difference = (left - right) * (1 if match[1].lower() == "north" else -1)
    else:
        return None
    if abs(difference) <= 1e-12:
        return result("coordinate_comparison", "Neither point is distinguishable at this precision.", resolved=False)
    leader = "first" if difference > 0 else "second"
    return result("coordinate_comparison", f"The {leader} point {_CONVENTION}")
