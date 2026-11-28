from __future__ import annotations

import random
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta

from clm_shared.envelope import DEFAULT_HUB_ID, Event, make_event
from clm_shared.fleet import BIKE, RiderSpec, default_fleet
from clm_shared.geo import haversine_m
from clm_shared.places import ANNA_SALAI_BUFFER_M, ANNA_SALAI_POLYLINE, HUB
from clm_shared.policy import OVERLOAD_WAIT_S
from clm_shared.roads import RoadNetwork
from clm_shared.speed import speed_kmh

from . import naive
from .clock import SimClock
from .demand import SURGE_MULTIPLIER, arrivals_this_second, new_order, rate_per_hour
from .model import Order, OrderStatus, Rescue, Rider, RiderState
from .movement import Path, PathLeg
from .scenarios import JAM_FACTOR, Scenario, ScenarioBoard

REGISTER_EVERY_S = 60
PREP_S = (60, 120)
DWELL_S = (60, 180)
NOT_HOME_WAIT_S = 300
BATTERY_PCT_PER_KM = 1.2
SUGGESTION_MEMORY = 500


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
        base_not_home_rate: float = 0.03,
        wall_now: Callable[[], datetime] | None = None,
        open_at: time | None = None,
        close_at: time | None = None,
    ) -> None:
        self.net = net
        self.hub_node = net.nearest_node(HUB.lat, HUB.lon)
        hub_node = self.hub_node
        self.rng = random.Random(seed)
        self.demand_rng = random.Random(f"demand:{seed}")
        self.clock = SimClock(start, speed)
        self._wall_now = wall_now or (lambda: datetime.now(UTC))
        self.riders = {
            spec.rider_id: Rider(
                spec,
                HUB.lat,
                HUB.lon,
                node=hub_node,
                battery_pct=round(self.rng.uniform(80, 100), 1)
                if spec.vehicle.has_battery
                else None,
            )
            for spec in build_fleet(rider_count)
        }
        self.orders: dict[str, Order] = {}
        self._demand = demand
        self.base_not_home_rate = base_not_home_rate
        self._outbox: list[Event] = []
        self.mode = "suggest"
        self.board = ScenarioBoard()
        self._suggestions: OrderedDict[str, list[dict]] = OrderedDict()
        self._jam_edges: set[tuple[int, int]] | None = None
        self._elapsed_s = 0
        self._hours = (open_at or start.time(), close_at) if close_at else None

    @property
    def elapsed_s(self) -> int:
        return self._elapsed_s

    def summary(self) -> str:
        orders = list(self.orders.values())
        by_status = {st: sum(1 for o in orders if o.status is st) for st in OrderStatus}
        states = {st: sum(1 for r in self.riders.values() if r.state is st) for st in RiderState}
        failed = sum(1 for o in orders if o.attempted)
        scenarios = ",".join(self.board.active) or "-"
        return (
            f"sim {self.clock.now:%H:%M:%S} x{self.clock.speed:g} mode={self.mode} "
            f"orders placed={len(orders)} waiting={by_status[OrderStatus.PLACED]} "
            f"assigned={by_status[OrderStatus.ASSIGNED]} carried={by_status[OrderStatus.CARRIED]} "
            f"delivered={by_status[OrderStatus.DELIVERED]} failed_attempts={failed} "
            f"riders idle={states[RiderState.IDLE]} prep={states[RiderState.PREP]} "
            f"riding={states[RiderState.RIDING]} serving={states[RiderState.SERVING]} "
            f"scenarios={scenarios}"
        )

    def step(self) -> list[Event]:
        events, self._outbox = self._outbox, []
        events.extend(self._ended(s) for s in self.board.expire(self.clock.now))
        if self._elapsed_s % REGISTER_EVERY_S == 0:
            events.extend(self._registered())
        if self._demand and self.is_open():
            events.extend(self._new_orders())
        if self.mode == "suggest":
            events.extend(self._naive_dispatch())
        events.extend(self._drive_riders())
        events.extend(self._positions())
        self.clock.tick()
        self._elapsed_s += 1
        if not self.is_open() and self._drained():
            self.clock.now = self._next_opening()
        return events

    def is_open(self) -> bool:
        return self.is_open_at(self.clock.now)

    def is_open_at(self, moment: datetime) -> bool:
        if self._hours is None:
            return True
        open_at, close_at = self._hours
        now = moment.astimezone(self.clock.now.tzinfo).time()
        if open_at <= close_at:
            return open_at <= now < close_at
        return now >= open_at or now < close_at

    def _drained(self) -> bool:
        busy = any(o.status is not OrderStatus.DELIVERED for o in self.orders.values())
        return (
            not busy
            and not self._outbox
            and all(r.state is RiderState.IDLE for r in self.riders.values())
        )

    def _next_opening(self) -> datetime:
        open_at = self._hours[0]
        candidate = self.clock.now.replace(
            hour=open_at.hour, minute=open_at.minute, second=open_at.second, microsecond=0
        )
        return candidate if candidate > self.clock.now else candidate + timedelta(days=1)

    def handle(self, event: Event) -> None:
        data = event.data
        if event.type == "command.sim_speed":
            self.clock.set_speed(float(data["factor"]))
        elif event.type == "command.dispatch_mode":
            self.mode = data["mode"]
        elif event.type == "dispatch.suggestion":
            self._suggestions[data["suggestion_id"]] = data.get("moves") or []
            while len(self._suggestions) > SUGGESTION_MEMORY:
                self._suggestions.popitem(last=False)
        elif event.type == "dispatch.assignment":
            if self.mode == "auto":
                self._apply_move(data["order_id"], data["rider_id"], "auto")
        elif event.type == "command.accept_suggestion":
            for move in self._suggestions.pop(data["suggestion_id"], []):
                self._apply_move(move["order_id"], move["to"], "suggestion")
        elif event.type == "command.dismiss_suggestion":
            self._suggestions.pop(data["suggestion_id"], None)
        elif event.type == "command.scenario":
            scenario = self.board.start(data["name"], data.get("params") or {}, self.clock.now)
            if scenario is not None:
                self._outbox.append(
                    self._emit(
                        "scenario.started",
                        scenario.rider_id,
                        data={"name": scenario.name, "params": scenario.params},
                    )
                )

    def _apply_move(self, order_id: str, rider_id: str, by: str) -> None:
        order, rider = self.orders.get(order_id), self.riders.get(rider_id)
        if order is None or rider is None or order.rider_id == rider_id:
            return
        if order.status in (OrderStatus.PLACED, OrderStatus.ASSIGNED):
            if order.status is OrderStatus.ASSIGNED:
                self._unassign(order)
            self._outbox.append(self._assign(order, rider, by))
        elif order.status is OrderStatus.CARRIED and by == "suggestion":
            self._schedule_rescue(order, rider, by)

    def _unassign(self, order: Order) -> None:
        previous = self.riders[order.rider_id]
        previous.orders.remove(order)
        if previous.state is RiderState.PREP and not previous.orders:
            previous.state = RiderState.IDLE

    def _schedule_rescue(self, order: Order, helper: Rider, by: str) -> None:
        for rescue in helper.rescues:
            if rescue.stuck_id == order.rider_id:
                rescue.order_ids.append(order.order_id)
                return
        helper.rescues.append(Rescue(order.rider_id, [order.order_id], by))
        if helper.state in (RiderState.IDLE, RiderState.RIDING):
            self._plan_next(helper)

    def _ended(self, scenario: Scenario) -> Event:
        return self._emit("scenario.ended", scenario.rider_id, data={"name": scenario.name})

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
        count = arrivals_this_second(self.demand_rng, rate_per_hour(hour) * self._surge())
        events = []
        for _ in range(count):
            order = new_order(self.net, self.demand_rng, self.clock.now, len(self.orders) + 1)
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
        idle = [
            r
            for r in self.riders.values()
            if r.state is RiderState.IDLE and not r.orders and not self.board.punctured(r.rider_id)
        ]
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
            self._start_prep(rider)
        return self._emit(
            "order.assigned", rider.rider_id, order.order_id, {"rider_id": rider.rider_id, "by": by}
        )

    def _start_prep(self, rider: Rider) -> None:
        rider.state = RiderState.PREP
        rider.until = self.clock.now + timedelta(seconds=self.rng.randint(*PREP_S))

    def _surge(self) -> float:
        return SURGE_MULTIPLIER if self.board.is_active("lunch_surge") else 1.0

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

    def _drive_riders(self) -> list[Event]:
        events: list[Event] = []
        for rider in self.riders.values():
            rider.speed_kmh = 0.0
            if self.board.punctured(rider.rider_id):
                if rider.state is RiderState.SERVING and self.clock.now >= rider.until:
                    events.extend(self._finish_drop(rider))
                continue
            if rider.state is RiderState.RIDING and rider.purpose == "drop":
                if rider.target not in rider.orders:
                    self._plan_next(rider)
            if rider.state is RiderState.PREP and self.clock.now >= rider.until:
                if rider.overloaded and not rider.load_secured:
                    rider.load_secured = True
                    rider.until = self.clock.now + timedelta(seconds=OVERLOAD_WAIT_S)
                else:
                    rider.load_secured = False
                    events.extend(self._depart(rider))
            elif rider.state is RiderState.RIDING:
                events.extend(self._ride(rider))
            elif rider.state is RiderState.SERVING and self.clock.now >= rider.until:
                events.extend(self._finish_drop(rider))
        return events

    def _depart(self, rider: Rider) -> list[Event]:
        events = []
        for order in rider.orders:
            if order.status is OrderStatus.ASSIGNED:
                order.status = OrderStatus.CARRIED
                events.append(
                    self._emit(
                        "order.picked_up",
                        rider.rider_id,
                        order.order_id,
                        {"rider_id": rider.rider_id},
                    )
                )
        self._plan_next(rider)
        return events

    def _plan_next(self, rider: Rider) -> None:
        targets = [o for o in rider.orders if o.status is OrderStatus.CARRIED and not o.returning]
        rider.target = None
        if rider.rescues:
            stuck = self.riders[rider.rescues[0].stuck_id]
            rider.purpose, rider.goal = "rescue", self.net.nearest_node(stuck.lat, stuck.lon)
        elif targets:
            rider.target = min(
                targets, key=lambda o: haversine_m(rider.lat, rider.lon, o.drop_lat, o.drop_lon)
            )
            rider.purpose, rider.goal = "drop", rider.target.drop_node
        else:
            rider.purpose, rider.goal = "return", self.hub_node
        rider.path = self._path_to(rider)
        rider.state = RiderState.RIDING

    def _path_to(self, rider: Rider) -> Path:
        hour = self.clock.now.hour
        current = rider.path.current_leg if rider.path is not None else None
        if current is None:
            return Path.from_route(self.net.route(rider.node, rider.goal, hour), self.rng)
        ahead = rider.path
        rest = Path.from_route(self.net.route(current.edge[1], rider.goal, hour), self.rng)
        head = PathLeg(current.len_m - ahead.off_m, current.road_class, current.edge, current.noise)
        return rest.with_head((rider.lat, rider.lon), head)

    def _leg_kmh(self, leg: PathLeg) -> float:
        jammed = self.board.is_active("jam") and leg.edge in self._corridor_edges()
        kmh = speed_kmh(
            leg.road_class,
            self.clock.now.hour,
            rain=self.board.is_active("rain"),
            jam_factor=JAM_FACTOR if jammed else 1.0,
        )
        return kmh * leg.noise

    def _corridor_edges(self) -> set[tuple[int, int]]:
        if self._jam_edges is None:
            self._jam_edges = self.net.edges_near_polyline(ANNA_SALAI_POLYLINE, ANNA_SALAI_BUFFER_M)
        return self._jam_edges

    def _ride(self, rider: Rider) -> list[Event]:
        path = rider.path
        moved = path.advance(1.0, self._leg_kmh)
        rider.speed_kmh = moved * 3.6
        rider.lat, rider.lon = path.position()
        rider.heading = path.heading
        leg = path.current_leg
        if leg is not None:
            rider.road_class = leg.road_class
        if rider.battery_pct is not None:
            rider.battery_pct = max(0.0, rider.battery_pct - moved / 1000 * BATTERY_PCT_PER_KM)
        if not path.done:
            return []
        rider.path = None
        return self._arrive(rider)

    def _arrive(self, rider: Rider) -> list[Event]:
        rider.node = rider.goal
        if rider.purpose == "drop":
            rider.failing = not rider.target.attempted and self._customer_absent()
            wait = NOT_HOME_WAIT_S if rider.failing else self.rng.randint(*DWELL_S)
            rider.state = RiderState.SERVING
            rider.until = self.clock.now + timedelta(seconds=wait)
            return []
        if rider.purpose == "rescue":
            events = self._take_over(rider, rider.rescues.pop(0))
            self._plan_next(rider)
            return events
        for order in [o for o in rider.orders if o.status is OrderStatus.CARRIED]:
            order.status, order.rider_id, order.returning = OrderStatus.PLACED, None, False
            rider.orders.remove(order)
        if rider.orders:
            self._start_prep(rider)
        else:
            rider.state = RiderState.IDLE
        return []

    def _take_over(self, helper: Rider, rescue: Rescue) -> list[Event]:
        stuck = self.riders[rescue.stuck_id]
        events = []
        for order_id in rescue.order_ids:
            order = self.orders[order_id]
            serving = stuck.state is RiderState.SERVING and stuck.target is order
            if order not in stuck.orders or serving:
                continue
            stuck.orders.remove(order)
            helper.orders.append(order)
            order.rider_id, order.returning = helper.rider_id, False
            data = {"rider_id": helper.rider_id}
            events.append(
                self._emit(
                    "order.assigned",
                    helper.rider_id,
                    order_id,
                    {**data, "by": rescue.by},
                )
            )
            events.append(self._emit("order.picked_up", helper.rider_id, order_id, data))
        return events

    def _customer_absent(self) -> bool:
        forced, finished = self.board.consume_not_home()
        if finished is not None:
            self._outbox.append(self._ended(finished))
        return forced or self.rng.random() < self.base_not_home_rate

    def _finish_drop(self, rider: Rider) -> list[Event]:
        order = rider.target
        if rider.failing:
            order.attempted = order.returning = True
            event = self._emit(
                "order.attempt_failed",
                rider.rider_id,
                order.order_id,
                {"rider_id": rider.rider_id, "reason": "customer_not_home"},
            )
        else:
            order.status = OrderStatus.DELIVERED
            rider.orders.remove(order)
            event = self._emit(
                "order.delivered", rider.rider_id, order.order_id, {"rider_id": rider.rider_id}
            )
        self._plan_next(rider)
        return [event]
