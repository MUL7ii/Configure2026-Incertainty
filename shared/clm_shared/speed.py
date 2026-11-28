from __future__ import annotations

from typing import Final

ROAD_CLASSES: Final = ("primary", "secondary", "tertiary", "residential", "other")

FREE_FLOW_KMH: Final = {"primary": 32.0, "secondary": 27.0, "tertiary": 24.0, "residential": 18.0}
CONGESTION_SENSITIVITY: Final = {
    "primary": 1.0,
    "secondary": 1.0,
    "tertiary": 0.9,
    "residential": 0.6,
}
HOURLY_FLOW: Final = (
    1.00, 1.00, 1.00, 1.00, 1.00, 0.97, 0.85, 0.70, 0.60, 0.59, 0.67, 0.73,
    0.74, 0.73, 0.74, 0.72, 0.66, 0.55, 0.50, 0.50, 0.58, 0.72, 0.88, 0.95,
)  # fmt: skip
TWO_WHEELER_FACTOR: Final = 0.8
RAIN_MULTIPLIER: Final = 0.7
OTHER_SHARE_OF_RESIDENTIAL: Final = 0.6
OTHER_MIN_KMH: Final = 8.0

_TAG_TO_CLASS: Final = {
    "primary": "primary",
    "primary_link": "primary",
    "trunk": "primary",
    "trunk_link": "primary",
    "secondary": "secondary",
    "secondary_link": "secondary",
    "tertiary": "tertiary",
    "tertiary_link": "tertiary",
    "residential": "residential",
    "unclassified": "residential",
}


def normalize_road_class(highway: str) -> str:
    return _TAG_TO_CLASS.get(highway, "other")


def free_flow_kmh(road_class: str) -> float:
    cls = normalize_road_class(road_class)
    if cls == "other":
        return max(OTHER_MIN_KMH, OTHER_SHARE_OF_RESIDENTIAL * FREE_FLOW_KMH["residential"])
    return FREE_FLOW_KMH[cls]


def speed_kmh(road_class: str, hour: int, rain: bool = False, jam_factor: float = 1.0) -> float:
    if jam_factor <= 0:
        raise ValueError("jam_factor must be positive")
    cls = normalize_road_class(road_class)
    flow = HOURLY_FLOW[int(hour) % 24]
    if cls == "other":
        base = _congested("residential", flow)
        base = max(OTHER_MIN_KMH, OTHER_SHARE_OF_RESIDENTIAL * base)
    else:
        base = _congested(cls, flow)
    return base * (RAIN_MULTIPLIER if rain else 1.0) * jam_factor


def _congested(cls: str, flow: float) -> float:
    loss = (1.0 - flow) * CONGESTION_SENSITIVITY[cls] * TWO_WHEELER_FACTOR
    return FREE_FLOW_KMH[cls] * (1.0 - loss)
