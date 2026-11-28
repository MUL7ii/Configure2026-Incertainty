from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, datetime

from clm_shared.envelope import DEFAULT_HUB_ID, Event, make_event
from clm_shared.fleet import BIKE, RiderSpec, default_fleet
from clm_shared.places import HUB
from clm_shared.roads import RoadNetwork

from .clock import SimClock
from .demand import arrivals_this_second, new_order, rate_per_hour
from .model import Order, Rider

REGISTER_EVERY_S = 60


def build_fleet(count: int) -> list[RiderSpec]:
    fleet = default_fleet()
    while len(fleet) < count:
        fleet.append(RiderSpec(f"R{len(fleet) + 1}", BIKE))
    return fleet[:count]


class World:
    def __init__(
        self,
        net: RoadNetwork,
        *,
        seed: int,
        start: datetime,
        speed: float = 5.0,
        rider_count: int = 15,
        wall_now: Callable[[], datetime] | None = None,
    ) -> None:
        self.net = net
        self.rng = random.Random(seed)
        self.clock = SimClock(start, speed)
        self._wall_now = wall_now or (lambda: datetime.now(UTC))
        self.riders = {
            spec.rider_id: Rider(
                spec,
                HUB.lat,
                HUB.lon,
                battery_pct=round(self.rng.uniform(80, 100), 1)
                if spec.vehicle.has_battery
                else None,
            )
            for spec in build_fleet(rider_count)
        }
        self.orders: dict[str, Order] = {}
        self._elapsed_s = 0

    def step(self) -> list[Event]:
        events: list[Event] = []
        if self._elapsed_s % REGISTER_EVERY_S == 0:
            events.extend(self._registered())
        events.extend(self._new_orders())
        events.extend(self._positions())
        self.clock.tick()
        self._elapsed_s += 1
        return events

    def _emit(
        self,
        type_: str,
        rider_id: str | None = None,
        order_id: str | None = None,
        **data,
    ) -> Event:
        return make_event(
            type_,
            self.clock.now,
            hub_id=DEFAULT_HUB_ID,
            rider_id=rider_id,
            order_id=order_id,
            data=data,
            wall_ts=self._wall_now(),
        )

    def _registered(self) -> list[Event]:
        return [
            self._emit(
                "rider.registered",
                rider.rider_id,
                vehicle=rider.spec.vehicle.name,
                cap_kg=rider.spec.vehicle.cap_kg,
                cap_l=rider.spec.vehicle.cap_l,
            )
            for rider in self.riders.values()
        ]

    def _new_orders(self) -> list[Event]:
        hour = self.clock.now.hour + self.clock.now.minute / 60.0
        count = arrivals_this_second(self.rng, rate_per_hour(hour) * self._surge())
        events = []
        for _ in range(count):
            order = new_order(self.net, self.rng, self.clock.now, len(self.orders) + 1)
            self.orders[order.order_id] = order
            events.append(
                self._emit(
                    "order.placed",
                    order_id=order.order_id,
                    drop={"lat": order.drop_lat, "lon": order.drop_lon},
                    locality=order.locality,
                    promise_ts=order.promise_at.isoformat(),
                    weight_kg=order.weight_kg,
                    volume_l=order.volume_l,
                    bulk=order.bulk,
                )
            )
        return events

    def _surge(self) -> float:
        return 1.0

    def _positions(self) -> list[Event]:
        return [self._position(rider) for rider in self.riders.values()]

    def _position(self, rider: Rider) -> Event:
        data = {
            "lat": round(rider.lat, 6),
            "lon": round(rider.lon, 6),
            "speed_kmh": round(rider.speed_kmh, 1),
            "heading": round(rider.heading),
            "road_class": rider.road_class,
        }
        if rider.battery_pct is not None:
            data["battery_pct"] = round(rider.battery_pct, 1)
        return self._emit("rider.position", rider.rider_id, **data)
