from __future__ import annotations

import math
import random
from datetime import datetime, timedelta
from typing import Final

from clm_shared.geo import LatLon, haversine_m
from clm_shared.places import HUB, LOCALITIES
from clm_shared.roads import RoadNetwork

from .model import Order

OFF_PEAK_PER_HOUR: Final = 15.0
PEAK_PER_HOUR: Final = 60.0
SURGE_MULTIPLIER: Final = 2.5
RAMP_HOURS: Final = 0.5
PEAKS: Final = ((12.0, 14.0), (19.0, 21.5))


def rate_per_hour(hour: float) -> float:
    weight = max(_peak_weight(hour, start, end) for start, end in PEAKS)
    return OFF_PEAK_PER_HOUR + (PEAK_PER_HOUR - OFF_PEAK_PER_HOUR) * weight


def _peak_weight(hour: float, start: float, end: float) -> float:
    if start <= hour <= end:
        return 1.0
    gap = start - hour if hour < start else hour - end
    return max(0.0, 1.0 - gap / RAMP_HOURS)


def arrivals_this_second(rng: random.Random, per_hour: float) -> int:
    limit = math.exp(-per_hour / 3600.0)
    count, product = 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


PROMISE: Final = timedelta(minutes=30)
JITTER_M: Final = 250.0
MAX_DROP_RADIUS_M: Final = 3000.0
BULK_SHARE: Final = 0.10
BULK_KG: Final = (15, 20, 25, 30, 35, 40)
BASKET_MAX_KG: Final = 10.0
BASKET_MAX_L: Final = 35.0
BASKET_ITEMS: Final[tuple[tuple[float, float], ...]] = (
    (1.0, 1.0),  # milk
    (0.5, 0.5),  # curd
    (1.5, 6.0),  # vegetables
    (1.2, 4.0),  # fruit
    (5.0, 6.0),  # rice 5 kg
    (5.0, 7.0),  # atta
    (1.0, 1.5),  # dal
    (1.0, 1.2),  # oil
    (0.3, 2.0),  # snacks
    (0.2, 1.5),  # biscuits
    (0.4, 3.0),  # bread
    (0.5, 2.0),  # eggs
    (1.0, 2.5),  # detergent
    (0.3, 1.0),  # toiletries
    (2.0, 2.5),  # soft drinks
    (6.0, 7.0),  # bottled water
)
_M_PER_DEG_LAT = 111_195.0


def new_order(net: RoadNetwork, rng: random.Random, now: datetime, seq: int) -> Order:
    locality, node, (lat, lon) = _sample_drop(net, rng)
    bulk = rng.random() < BULK_SHARE
    weight, volume = _bulk_load(rng) if bulk else _basket(rng)
    return Order(
        order_id=f"O{seq:04d}",
        placed_at=now,
        promise_at=now + PROMISE,
        locality=locality,
        drop_node=node,
        drop_lat=lat,
        drop_lon=lon,
        weight_kg=weight,
        volume_l=volume,
        bulk=bulk,
    )


def _sample_drop(net: RoadNetwork, rng: random.Random) -> tuple[str, int, LatLon]:
    weights = [loc.weight for loc in LOCALITIES]
    while True:
        loc = rng.choices(LOCALITIES, weights)[0]
        radius = JITTER_M * math.sqrt(rng.random())
        angle = rng.uniform(0.0, 2.0 * math.pi)
        lat = loc.lat + radius * math.sin(angle) / _M_PER_DEG_LAT
        lon = loc.lon + radius * math.cos(angle) / (
            _M_PER_DEG_LAT * math.cos(math.radians(loc.lat))
        )
        node = net.nearest_node(lat, lon)
        point = net.latlon(node)
        if haversine_m(HUB.lat, HUB.lon, *point) <= MAX_DROP_RADIUS_M and point != (
            HUB.lat,
            HUB.lon,
        ):
            return loc.name, node, point


def _basket(rng: random.Random) -> tuple[float, float]:
    kg = litres = 0.0
    for _ in range(rng.randint(2, 7)):
        item_kg, item_l = rng.choice(BASKET_ITEMS)
        if kg + item_kg > BASKET_MAX_KG or litres + item_l > BASKET_MAX_L:
            break
        kg, litres = kg + item_kg, litres + item_l
    if kg == 0.0:
        kg, litres = 1.0, 1.0
    return round(kg, 1), round(litres, 1)


def _bulk_load(rng: random.Random) -> tuple[float, float]:
    kg = float(rng.choice(BULK_KG))
    return kg, round(kg * rng.uniform(1.0, 1.3), 1)
