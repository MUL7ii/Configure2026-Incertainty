from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Final

from clm_shared.fleet import CARGO_3W
from clm_shared.geo import bearing_deg, haversine_m
from clm_shared.places import HUB

from .model import Order, Rider

BATCH_WAIT_S: Final = 120.0
BULK_WAIT_S: Final = 300.0
MAX_BEARING_GAP_DEG: Final = 45.0


def decide(
    now: datetime, pending: Sequence[Order], idle: Sequence[Rider]
) -> list[tuple[Rider, list[Order]]]:
    free = list(idle)
    used: set[str] = set()
    plan: list[tuple[Rider, list[Order]]] = []
    for order in sorted(pending, key=lambda o: o.placed_at):
        if not free:
            break
        if order.order_id in used:
            continue
        waited = (now - order.placed_at).total_seconds()
        if order.bulk:
            batch = [order]
            rider = _pick_bulk_rider(free, waited)
        else:
            mate = _batch_mate(order, pending, used)
            batch = [order] if mate is None else [order, mate]
            rider = _pick_rider(free) if mate or waited >= BATCH_WAIT_S else None
        if rider is None:
            continue
        free.remove(rider)
        used.update(o.order_id for o in batch)
        plan.append((rider, batch))
    return plan


def _is_cargo(rider: Rider) -> bool:
    return rider.spec.vehicle.name == CARGO_3W.name


def _pick_rider(free: Sequence[Rider]) -> Rider:
    pool = [r for r in free if not _is_cargo(r)] or list(free)
    return min(pool, key=lambda r: haversine_m(r.lat, r.lon, HUB.lat, HUB.lon))


def _pick_bulk_rider(free: Sequence[Rider], waited_s: float) -> Rider | None:
    cargo = [r for r in free if _is_cargo(r)]
    if cargo:
        return cargo[0]
    return free[0] if waited_s >= BULK_WAIT_S else None


def _batch_mate(order: Order, pending: Sequence[Order], used: set[str]) -> Order | None:
    heading = _hub_bearing(order)
    for other in sorted(pending, key=lambda o: o.placed_at):
        if other is order or other.bulk or other.order_id in used:
            continue
        gap = abs(_hub_bearing(other) - heading) % 360
        if min(gap, 360 - gap) <= MAX_BEARING_GAP_DEG:
            return other
    return None


def _hub_bearing(order: Order) -> float:
    return bearing_deg(HUB.lat, HUB.lon, order.drop_lat, order.drop_lon)
