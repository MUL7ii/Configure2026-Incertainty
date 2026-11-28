from __future__ import annotations

from collections.abc import Sequence
from math import asin, atan2, cos, degrees, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000.0

LatLon = tuple[float, float]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    dl = radians(lon2 - lon1)
    y = sin(dl) * cos(p2)
    x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)
    return degrees(atan2(y, x)) % 360


def polyline_length_m(points: Sequence[LatLon]) -> float:
    return sum(haversine_m(*a, *b) for a, b in zip(points, points[1:], strict=False))


def interpolate(points: Sequence[LatLon], distance_m: float) -> LatLon:
    if not points:
        raise ValueError("polyline is empty")
    if distance_m <= 0:
        return points[0]
    remaining = distance_m
    for a, b in zip(points, points[1:], strict=False):
        seg = haversine_m(*a, *b)
        if remaining <= seg:
            t = remaining / seg if seg else 0.0
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        remaining -= seg
    return points[-1]
