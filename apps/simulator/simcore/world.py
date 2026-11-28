from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, datetime

from clm_shared.envelope import DEFAULT_HUB_ID, Event, make_event
from clm_shared.fleet import BIKE, RiderSpec, default_fleet
from clm_shared.places import HUB
from clm_shared.roads import RoadNetwork

from . import naive
from .clock import SimClock
from .demand import arrivals_this_second, new_order, rate_per_hour
from .model import Order, OrderStatus, Rider, RiderState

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
        demand: bool = True,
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
        self._demand = demand
        self._outbox: list[Event] = []
        self.mode = "suggest"
        self._elapsed_s = 0

    def step(self) -> list[Event]:
        events, self._outbox = self._outbox, []
        if self._elapsed_s % REGISTER_EVERY_S == 0:
            events.extend(self._registered())
        if self._demand:
            events.extend(self._new_orders())
        if self.mode == "suggest":
            events.extend(self._naive_dispatch())
        events.extend(self._positions())
        self.clock.tick()
        self._elapsed_s += 1
        return events

    def _emit(
        self,
        type_: str,
        rider_id: str | None = None,
        order_id: str | None = None,
        data: dict | None = None,
    ) -> Event:
        return make_event(
            type_,
            self.clock.now,
            hub_id=DEFAULT_HUB_ID,
            rider_id=rider_id,
            order_id=order_id,
            data=data or {},
            wall_ts=self._wall_now(),
        )

    def _registered(self) -> list[Event]:
        return [
            self._emit(
                "rider.registered",
                rider.rider_id,
                data={
                    "vehicle": rider.spec.vehicle.name,
                    "cap_kg": rider.spec.vehicle.cap_kg,
                    "cap_l": rider.spec.vehicle.cap_l,
                },
            )
            for rider in self.riders.values()
        ]

    def _new_orders(self) -> list[Event]:
        hour = self.clock.now.hour + self.clock.now.minute / 60.0
        count = arrivals_this_second(self.rng, rate_per_hour(hour) * self._surge())
        events = []
        for _ in range(count):
            order = new_order(self.net, self.rng, self.clock.now, len(self.orders) + 1)
            events.append(self._place(order))
        return events

    def add_order(self, order: Order) -> None:
        self._outbox.append(self._place(order))

    def _place(self, order: Order) -> Event:
        self.orders[order.order_id] = order
        return self._emit(
            "order.placed",
            order_id=order.order_id,
            data={
                "drop": {"lat": order.drop_lat, "lon": order.drop_lon},
                "locality": order.locality,
                "promise_ts": order.promise_at.isoformat(),
                "weight_kg": order.weight_kg,
                "volume_l": order.volume_l,
                "bulk": order.bulk,
            },
        )

    def _naive_dispatch(self) -> list[Event]:
        pending = [o for o in self.orders.values() if o.status is OrderStatus.PLACED]
        idle = [r for r in self.riders.values() if r.state is RiderState.IDLE and not r.orders]
        events = []
        for rider, batch in naive.decide(self.clock.now, pending, idle):
            for order in batch:
                events.append(self._assign(order, rider, "naive"))
        return events

    def _assign(self, order: Order, rider: Rider, by: str) -> Event:
        order.status = OrderStatus.ASSIGNED
        order.rider_id = rider.rider_id
        rider.orders.append(order)
        if rider.state is RiderState.IDLE:
            rider.state = RiderState.PREP
        return self._emit(
            "order.assigned", rider.rider_id, order.order_id, {"rider_id": rider.rider_id, "by": by}
        )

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
        return self._emit("rider.position", rider.rider_id, data=data)
