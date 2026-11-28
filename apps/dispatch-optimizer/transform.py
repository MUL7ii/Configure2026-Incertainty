from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import solver as solving
from solver import Order, Plan, Problem, Rider

from clm_shared.derive import derive
from clm_shared.envelope import IST, Event
from clm_shared.fleet import Vehicle, can_carry
from clm_shared.places import HUB, Hub
from clm_shared.policy import OVERLOAD_WAIT_S, STUCK_HOLD_S
from clm_shared.roads import RoadNetwork

log = logging.getLogger("clm.optimizer")

DEBOUNCE_S = 10.0
RETRY_S = 30.0
MIN_SAVING_S = 120.0
SUGGESTION_TTL_S = 120.0
AUTO_EVERY_S = 15.0
UNREACHABLE_S = 3 * 3600.0
CACHE_LIMIT = 400

SolveFn = Callable[..., Plan | None]


@dataclass
class _Rider:
    lat: float
    lon: float
    node: int
    vehicle: Vehicle | None = None
    stuck_since: datetime | None = None
    overloaded: bool = False


@dataclass
class _Order:
    drop: int
    promise: datetime
    kg: float
    litres: float
    bulk: bool
    rider: str | None = None
    picked: bool = False


@dataclass
class _Suggestion:
    created: datetime
    orders: frozenset[str]


@dataclass
class _Travel:
    network: RoadNetwork
    hour: int
    rain: bool
    cache: dict[tuple, dict[int, float]] = field(default_factory=dict)

    def __call__(self, a: int, b: int) -> float:
        if a == b:
            return 0.0
        key = (a, self.hour, self.rain)
        times = self.cache.get(key)
        if times is None:
            if len(self.cache) > CACHE_LIMIT:
                self.cache.clear()
            times = self.cache[key] = self.network.travel_times_from(a, self.hour, self.rain)
        return times.get(b, UNREACHABLE_S)


class DispatchOptimizer:
    def __init__(
        self,
        network: RoadNetwork,
        hub: Hub = HUB,
        solve_fn: SolveFn = solving.solve,
        time_limit_ms: int = 300,
    ) -> None:
        self._net = network
        self._hub_node = network.nearest_node(hub.lat, hub.lon)
        self._solve = solve_fn
        self._limit = time_limit_ms
        self._riders: dict[str, _Rider] = {}
        self._orders: dict[str, _Order] = {}
        self._at_risk: set[str] = set()
        self._rain = False
        self._mode = "suggest"
        self._trigger_at: datetime | None = None
        self._last_auto: datetime | None = None
        self._open: dict[str, _Suggestion] = {}
        self._counter = 0
        self.last_solve_ms = 0.0

    def handle(self, event: Event) -> list[Event]:
        out = self._ingest(event)
        out += self._expire(event)
        if self._mode == "auto":
            out += self._auto(event)
        elif self._trigger_at is not None and self._due(event.sim_ts, self._trigger_at, DEBOUNCE_S):
            out += self._suggest(event)
        return out

    @staticmethod
    def _due(now: datetime, since: datetime, wait_s: float) -> bool:
        return (now - since).total_seconds() >= wait_s

    def _ingest(self, event: Event) -> list[Event]:
        data = event.data
        match event.type:
            case "rider.position":
                rider = self._riders.get(event.rider_id)
                node = self._net.nearest_node(data["lat"], data["lon"])
                if rider is None:
                    self._riders[event.rider_id] = _Rider(data["lat"], data["lon"], node)
                else:
                    rider.lat, rider.lon, rider.node = data["lat"], data["lon"], node
            case "rider.registered":
                vehicle = Vehicle(data["vehicle"], data["cap_kg"], data["cap_l"])
                rider = self._riders.get(event.rider_id)
                if rider is None:
                    self._riders[event.rider_id] = _Rider(0.0, 0.0, -1, vehicle)
                else:
                    rider.vehicle = vehicle
            case "order.placed":
                self._orders[event.order_id] = _Order(
                    drop=self._net.nearest_node(data["drop"]["lat"], data["drop"]["lon"]),
                    promise=datetime.fromisoformat(data["promise_ts"]),
                    kg=data["weight_kg"],
                    litres=data["volume_l"],
                    bulk=bool(data.get("bulk")),
                )
            case "order.assigned":
                order = self._orders.get(event.order_id)
                if order is not None:
                    order.rider = data.get("rider_id") or event.rider_id
            case "order.picked_up":
                order = self._orders.get(event.order_id)
                if order is not None:
                    order.picked = True
            case "order.delivered" | "order.attempt_failed":
                self._orders.pop(event.order_id, None)
                self._at_risk.discard(event.order_id)
            case "order.at_risk":
                self._at_risk.add(event.order_id)
                self._arm(event.sim_ts)
            case "order.recovered":
                self._at_risk.discard(event.order_id)
            case "rider.stuck":
                rider = self._riders.get(event.rider_id)
                if rider is not None:
                    rider.stuck_since = datetime.fromisoformat(data["since_ts"])
                self._arm(event.sim_ts)
            case "rider.recovered":
                rider = self._riders.get(event.rider_id)
                if rider is not None:
                    rider.stuck_since = None
            case "rider.overloaded":
                rider = self._riders.get(event.rider_id)
                if rider is not None:
                    rider.overloaded = True
                self._arm(event.sim_ts)
            case "rider.load":
                rider = self._riders.get(event.rider_id)
                if rider is not None:
                    rider.overloaded = bool(data.get("overloaded"))
            case "scenario.started" | "scenario.ended":
                if data.get("name") == "rain":
                    self._rain = event.type == "scenario.started"
            case "command.dispatch_mode":
                self._mode = data["mode"]
                self._trigger_at = None
            case "command.accept_suggestion":
                return self._close(event, data["suggestion_id"], "accepted")
            case "command.dismiss_suggestion":
                return self._close(event, data["suggestion_id"], "dismissed")
        return []

    def _arm(self, now: datetime) -> None:
        if self._trigger_at is None:
            self._trigger_at = now

    def _close(self, event: Event, suggestion_id: str, outcome: str) -> list[Event]:
        if self._open.pop(suggestion_id, None) is None:
            return []
        data = {"suggestion_id": suggestion_id, "outcome": outcome}
        return [derive(event, "dispatch.suggestion_closed", data=data)]

    def _expire(self, event: Event) -> list[Event]:
        stale = [
            sid
            for sid, s in self._open.items()
            if self._due(event.sim_ts, s.created, SUGGESTION_TTL_S)
        ]
        out: list[Event] = []
        for sid in stale:
            out += self._close(event, sid, "expired")
        return out

    def _problem(self, now: datetime, auto: bool) -> Problem:
        riders = [
            Rider(
                rid,
                r.node,
                r.vehicle.cap_kg,
                r.vehicle.cap_l,
                r.vehicle,
                self._hold(r, now),
                r.stuck_since is not None,
            )
            for rid, r in sorted(self._riders.items())
            if r.vehicle is not None and r.node >= 0
        ]
        known = {r.id for r in riders}
        stuck = {r.id for r in riders if r.stuck}
        orders: list[Order] = []
        for oid, o in sorted(self._orders.items()):
            if auto:
                if o.rider is not None and o.rider not in known:
                    continue
                movable = o.rider is None
            else:
                if o.rider not in known:
                    continue
                movable = not o.picked or o.rider in stuck
            due = (o.promise - now).total_seconds()
            orders.append(
                Order(oid, o.drop, due, o.kg, o.litres, o.bulk, o.rider, o.picked, movable)
            )
        travel = _Travel(self._net, now.astimezone(IST).hour, self._rain)
        return Problem(riders, orders, self._hub_node, travel)

    @staticmethod
    def _hold(rider: _Rider, now: datetime) -> float:
        if rider.stuck_since is not None:
            return (now - rider.stuck_since).total_seconds() + STUCK_HOLD_S
        return OVERLOAD_WAIT_S if rider.overloaded else 0.0

    def _run(self, problem: Problem) -> Plan:
        started = time.perf_counter()
        plan = self._solve(problem, time_limit_ms=self._limit)
        if plan is None:
            log.info("solver returned no plan, using greedy")
            plan = solving.greedy(problem)
        self.last_solve_ms = (time.perf_counter() - started) * 1000
        return plan

    def _suggest(self, event: Event) -> list[Event]:
        now = event.sim_ts
        self._trigger_at = None
        problem = self._problem(now, auto=False)
        if not problem.orders:
            return []
        before = solving.current_plan(problem)
        after = self._run(problem)
        if len(after) < len(before):
            return []
        late_before = solving.total_lateness(problem, before)
        late_after = solving.total_lateness(problem, after)
        saves = late_before - late_after
        if self._problems_remain():
            self._trigger_at = now + timedelta(seconds=RETRY_S - DEBOUNCE_S)
        if saves < MIN_SAVING_S:
            return []
        moved = [o for o in problem.orders if after[o.id].rider != o.rider]
        if not moved or any(o.id in s.orders for s in self._open.values() for o in moved):
            return []
        return [self._suggestion(event, problem, before, after, moved, late_before, late_after)]

    def _problems_remain(self) -> bool:
        return bool(self._at_risk) or any(
            r.stuck_since is not None or r.overloaded for r in self._riders.values()
        )

    def _suggestion(
        self,
        event: Event,
        problem: Problem,
        before: Plan,
        after: Plan,
        moved: list[Order],
        late_before: float,
        late_after: float,
    ) -> Event:
        due = {o.id: o.due_s for o in problem.orders}
        own = {
            o.id: max(
                0,
                round(
                    max(0.0, before[o.id].arrival_s - due[o.id])
                    - max(0.0, after[o.id].arrival_s - due[o.id])
                ),
            )
            for o in moved
        }
        saves = round(late_before - late_after)
        extra = max(0, saves - sum(own.values()))
        share, rest = divmod(extra, len(moved))
        moves = []
        for i, o in enumerate(moved):
            gain = own[o.id] + share + (1 if i < rest else 0)
            moves.append(
                {"order_id": o.id, "from": o.rider, "to": after[o.id].rider, "saves_s": gain}
            )
        rescue = any(o.picked for o in moved)
        split = any(self._riders[o.rider].overloaded for o in moved)
        kind = "rescue" if rescue else "split" if split else "reassign"
        alternatives = sum(max(0, len(problem.allowed(o)) - 1) for o in moved)
        constraints = ["capacity", "vehicle_type"]
        if late_after <= 0:
            constraints.append("promise")
        assert all(can_carry(problem.rider(after[o.id].rider).vehicle, o.bulk) for o in moved)
        self._counter += 1
        sid = f"S{self._counter}"
        self._open[sid] = _Suggestion(event.sim_ts, frozenset(o.id for o in moved))
        data = {
            "suggestion_id": sid,
            "kind": kind,
            "moves": moves,
            "saves_s": saves,
            "explain": {
                "late_before_s": round(late_before),
                "late_after_s": round(late_after),
                "constraints_ok": constraints,
                "alternatives": alternatives,
            },
        }
        return derive(event, "dispatch.suggestion", data=data)

    def _auto(self, event: Event) -> list[Event]:
        now = event.sim_ts
        if self._last_auto is None:
            self._last_auto = now
            return []
        if not self._due(now, self._last_auto, AUTO_EVERY_S):
            return []
        self._last_auto = now
        waiting = [oid for oid, o in self._orders.items() if o.rider is None]
        if not waiting:
            return []
        problem = self._problem(now, auto=True)
        plan = self._run(problem)
        out: list[Event] = []
        for oid in sorted(waiting):
            placement = plan.get(oid)
            if placement is None:
                continue
            self._orders[oid].rider = placement.rider
            data = {"order_id": oid, "rider_id": placement.rider, "mode": "auto"}
            out.append(
                derive(
                    event, "dispatch.assignment", rider_id=placement.rider, order_id=oid, data=data
                )
            )
        return out
