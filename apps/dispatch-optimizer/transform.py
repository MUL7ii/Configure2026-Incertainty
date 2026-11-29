from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

import solver as solving
from solver import Order, Plan, Problem, Rider

from clm_shared.derive import derive
from clm_shared.envelope import IST, Event
from clm_shared.fleet import Vehicle, can_carry
from clm_shared.places import ANNA_SALAI_BUFFER_M, ANNA_SALAI_POLYLINE, HUB, Hub
from clm_shared.policy import DEFAULT_JAM_FACTOR, OVERLOAD_WAIT_S, SERVICE_S, STUCK_HOLD_S
from clm_shared.roads import RoadNetwork

log = logging.getLogger("clm.optimizer")

DEBOUNCE_S = 10.0
RETRY_S = 30.0
MIN_SAVING_S = 120.0
SUGGESTION_TTL_S = 120.0
AUTO_EVERY_S = 15.0
UNREACHABLE_S = 3 * 3600.0
CACHE_LIMIT = 400
AUTO_MARGIN_S = 300.0
AUTO_MAX_STOPS = 2
BULK_CAPACITY_KG = 100.0
CLAIM_RETRY_S = 60.0
REQUEUE_PAD_S = 30.0
COMMIT_WITHIN_S = 60.0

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
    claimed: datetime | None = None
    retry_at: datetime | None = None


@dataclass
class _Suggestion:
    created: datetime
    orders: frozenset[str]


@dataclass
class _Travel:
    network: RoadNetwork
    hour: int
    rain: bool
    jam_edges: dict[tuple[int, int], float] | None = None
    cache: dict[tuple, dict[int, float]] = field(default_factory=dict)

    def __call__(self, a: int, b: int) -> float:
        if a == b:
            return 0.0
        key = (a, self.hour, self.rain, bool(self.jam_edges))
        times = self.cache.get(key)
        if times is None:
            if len(self.cache) > CACHE_LIMIT:
                self.cache.clear()
            times = self.cache[key] = self.network.travel_times_from(
                a, self.hour, self.rain, self.jam_edges
            )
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
        self._jam: float | None = None
        self._corridor: dict[tuple[int, int], float] | None = None
        self._mode = "suggest"
        self._trigger_at: datetime | None = None
        self._last_auto: datetime | None = None
        self._open: dict[str, _Suggestion] = {}
        self._counter = 0
        self.last_solve_ms = 0.0
        self.solves = 0
        self.fallbacks = 0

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
                    order.claimed = None
            case "order.picked_up":
                order = self._orders.get(event.order_id)
                if order is not None:
                    order.picked = True
            case "order.delivered":
                self._orders.pop(event.order_id, None)
                self._at_risk.discard(event.order_id)
            case "order.attempt_failed":
                self._requeue(event)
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
                started = event.type == "scenario.started"
                if data.get("name") == "rain":
                    self._rain = started
                elif data.get("name") == "puncture":
                    self._puncture(event, started)
                elif data.get("name") == "jam":
                    params = data.get("params") or {}
                    factor = params.get("factor", params.get("jam_factor", DEFAULT_JAM_FACTOR))
                    self._jam = float(factor) if started else None
            case "command.dispatch_mode":
                self._mode = data["mode"]
                self._trigger_at = None
            case "command.accept_suggestion":
                return self._close(event, data["suggestion_id"], "accepted")
            case "command.dismiss_suggestion":
                return self._close(event, data["suggestion_id"], "dismissed")
        return []

    def _puncture(self, event: Event, started: bool) -> None:
        rider_id = event.rider_id or (event.data.get("params") or {}).get("rider_id")
        rider = self._riders.get(rider_id)
        if rider is None:
            return
        if started:
            rider.stuck_since = rider.stuck_since or event.sim_ts
            self._arm(event.sim_ts)
        else:
            rider.stuck_since = None

    def _requeue(self, event: Event) -> None:
        self._at_risk.discard(event.order_id)
        order, rider = self._orders.get(event.order_id), self._riders.get(event.rider_id)
        if order is None:
            return
        back = 0.0
        if rider is not None and rider.node >= 0:
            times = self._net.travel_times_from(
                rider.node, event.sim_ts.astimezone(IST).hour, self._rain
            )
            back = times.get(self._hub_node, 0.0)
        order.rider, order.picked, order.claimed = None, False, None
        order.retry_at = event.sim_ts + timedelta(seconds=back + REQUEUE_PAD_S)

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
        travel = _Travel(self._net, now.astimezone(IST).hour, self._rain, self._jam_edges())
        carried: dict[str, list[int]] = defaultdict(list)
        for o in self._orders.values():
            if o.rider and o.picked:
                carried[o.rider].append(o.drop)
        riders = []
        for rid, r in sorted(self._riders.items()):
            if r.vehicle is None or r.node < 0:
                continue
            node, hold = r.node, self._hold(r, now)
            if auto and rid in carried:
                node, hold = self._hub_node, hold + self._round_s(travel, r.node, carried[rid])
            riders.append(
                Rider(
                    rid,
                    node,
                    r.vehicle.cap_kg,
                    r.vehicle.cap_l,
                    r.vehicle,
                    hold,
                    r.stuck_since is not None,
                    closed=not auto and r.overloaded,
                    reserved=auto and r.vehicle.cap_kg >= BULK_CAPACITY_KG,
                )
            )
        known = {r.id for r in riders}
        stuck = {r.id for r in riders if r.stuck}
        orders: list[Order] = []
        for oid, o in sorted(self._orders.items()):
            if auto:
                if o.picked or (o.rider is not None and o.rider not in known):
                    continue
                movable = o.rider is None
            else:
                if o.rider not in known:
                    continue
                movable = not o.picked or o.rider in stuck
            due = (o.promise - now).total_seconds() - (AUTO_MARGIN_S if auto else 0.0)
            orders.append(
                Order(oid, o.drop, due, o.kg, o.litres, o.bulk, o.rider, o.picked, movable)
            )
        return Problem(riders, orders, self._hub_node, travel)

    def _round_s(self, travel: _Travel, here: int, drops: list[int]) -> float:
        left, total = list(drops), 0.0
        while left:
            nxt = min(left, key=lambda d: travel(here, d))
            total += travel(here, nxt) + SERVICE_S
            left.remove(nxt)
            here = nxt
        return total + travel(here, self._hub_node)

    def _jam_edges(self) -> dict[tuple[int, int], float] | None:
        if not self._jam:
            return None
        if self._corridor is None:
            edges = self._net.edges_near_polyline(ANNA_SALAI_POLYLINE, ANNA_SALAI_BUFFER_M)
            self._corridor = dict.fromkeys(edges, 1.0)
        return dict.fromkeys(self._corridor, self._jam)

    @staticmethod
    def _hold(rider: _Rider, now: datetime) -> float:
        if rider.stuck_since is not None:
            return (now - rider.stuck_since).total_seconds() + STUCK_HOLD_S
        return OVERLOAD_WAIT_S if rider.overloaded else 0.0

    def _run(self, problem: Problem) -> Plan:
        started = time.perf_counter()
        plan = self._solve(problem, time_limit_ms=self._limit)
        self.solves += 1
        if plan is None:
            self.fallbacks += 1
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
        idle = self._idle_rescues(problem, before, after)
        if idle:
            problem.orders = [
                replace(o, movable=False) if o.id in idle else o for o in problem.orders
            ]
            after = self._run(problem)
            if len(after) < len(before):
                return []
        late_before = solving.total_lateness(problem, before)
        late_after = solving.total_lateness(problem, after)
        saves = late_before - late_after
        if self._problems_remain():
            self._trigger_at = now + timedelta(seconds=RETRY_S - DEBOUNCE_S)
        moved = [o for o in problem.orders if after[o.id].rider != o.rider]
        if saves < MIN_SAVING_S:
            heavy = {o.rider for o in moved if self._riders[o.rider].overloaded}
            if saves < 0 or not heavy:
                return []
            problem.orders = [
                o if o.rider in heavy else replace(o, movable=False) for o in problem.orders
            ]
            after = self._run(problem)
            late_after = solving.total_lateness(problem, after)
            if len(after) < len(before) or late_after > late_before:
                return []
            moved = [o for o in problem.orders if after[o.id].rider != o.rider]
            kept = self._fewest_to_fit(problem, moved, heavy)
            after = {**after, **{o.id: before[o.id] for o in moved if o not in kept}}
            moved = kept
        if not moved or any(o.id in s.orders for s in self._open.values() for o in moved):
            return []
        return [self._suggestion(event, problem, before, after, moved, late_before, late_after)]

    @staticmethod
    def _fewest_to_fit(problem: Problem, moved: list[Order], heavy: set[str]) -> list[Order]:
        chosen: list[Order] = []
        for rid in sorted(heavy):
            rider = problem.rider(rid)
            own = [o for o in problem.orders if o.rider == rid]
            kg, litres = sum(o.kg for o in own), sum(o.litres for o in own)
            candidates = sorted(
                (o for o in moved if o.rider == rid),
                key=lambda o: (can_carry(rider.vehicle, o.bulk), -o.kg, -o.litres),
            )
            for o in candidates:
                fits = kg <= rider.cap_kg and litres <= rider.cap_l
                if fits and can_carry(rider.vehicle, o.bulk):
                    break
                chosen.append(o)
                kg, litres = kg - o.kg, litres - o.litres
        return chosen

    @staticmethod
    def _idle_rescues(problem: Problem, before: Plan, after: Plan) -> set[str]:
        def late(plan: Plan, order: Order) -> float:
            return max(0.0, plan[order.id].arrival_s - order.due_s)

        return {
            o.id
            for o in problem.orders
            if o.picked
            and o.id in after
            and after[o.id].rider != o.rider
            and late(after, o) >= late(before, o)
        }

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

    @staticmethod
    def _unclaimed(order: _Order, now: datetime) -> bool:
        if order.rider is not None:
            return False
        if order.retry_at is not None and now < order.retry_at:
            return False
        return order.claimed is None or (now - order.claimed).total_seconds() >= CLAIM_RETRY_S

    @staticmethod
    def _near(problem: Problem, rider_id: str) -> bool:
        rider = problem.rider(rider_id)
        return rider.hold_s + problem.travel(rider.node, problem.hub) <= COMMIT_WITHIN_S

    def _auto(self, event: Event) -> list[Event]:
        now = event.sim_ts
        if self._last_auto is None:
            self._last_auto = now
            return []
        if not self._due(now, self._last_auto, AUTO_EVERY_S):
            return []
        self._last_auto = now
        waiting = [oid for oid, o in self._orders.items() if self._unclaimed(o, now)]
        if not waiting:
            return []
        problem = self._problem(now, auto=True)
        plan = self._run(problem)
        room = defaultdict(lambda: AUTO_MAX_STOPS)
        load: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for o in self._orders.values():
            if o.rider is not None and not o.picked:
                room[o.rider] -= 1
                load[o.rider][0] += o.kg
                load[o.rider][1] += o.litres
        out: list[Event] = []
        due = {o.id: o.due_s for o in problem.orders}
        placed = sorted((due[oid], oid) for oid in waiting if oid in plan)
        for _, oid in placed:
            placement = plan[oid]
            order, rider = self._orders[oid], problem.rider(placement.rider)
            kg, litres = load[rider.id][0] + order.kg, load[rider.id][1] + order.litres
            if room[rider.id] <= 0 or kg > rider.cap_kg or litres > rider.cap_l:
                continue
            if not self._near(problem, rider.id):
                continue
            room[rider.id] -= 1
            load[rider.id] = [kg, litres]
            self._orders[oid].claimed = now
            data = {"order_id": oid, "rider_id": placement.rider, "mode": "auto"}
            out.append(
                derive(
                    event, "dispatch.assignment", rider_id=placement.rider, order_id=oid, data=data
                )
            )
        return out
