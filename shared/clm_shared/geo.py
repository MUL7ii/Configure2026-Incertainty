from __future__ import annotations

from collections.abc import Sequence
from math import asin, atan2, cos, degrees, pi, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000.0

LatLon = tuple[float, float]

_M_PER_DEG = EARTH_RADIUS_M * pi / 180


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


def distance_to_polyline_m(lat: float, lon: float, points: Sequence[LatLon]) -> float:
    if not points:
        raise ValueError("polyline is empty")
    kx = cos(radians(lat)) * _M_PER_DEG
    ky = _M_PER_DEG
    px, py = lon * kx, lat * ky
    if len(points) == 1:
        return sqrt((points[0][1] * kx - px) ** 2 + (points[0][0] * ky - py) ** 2)
    best = float("inf")
    for a, b in zip(points, points[1:], strict=False):
        ax, ay, bx, by = a[1] * kx, a[0] * ky, b[1] * kx, b[0] * ky
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        t = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
        best = min(best, sqrt((ax + t * dx - px) ** 2 + (ay + t * dy - py) ** 2))
    return best
