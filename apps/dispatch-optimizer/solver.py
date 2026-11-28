from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from clm_shared.fleet import Vehicle, can_carry
from clm_shared.policy import SERVICE_S

PICKUP_S = 90.0
HORIZON_S = 6 * 3600
LATE_WEIGHT = 100
ARRIVAL_WEIGHT = 30
UNIT = 10
MIN_SEARCH_MS = 80
DROP_PENALTY = 10_000_000
PINNED_PENALTY = 100_000_000
MAX_TRAVEL_S = 3 * 3600
FALLBACK_STRATEGIES = (
    routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC,
    routing_enums_pb2.FirstSolutionStrategy.SAVINGS,
)


@dataclass(frozen=True)
class Rider:
    id: str
    node: int
    cap_kg: float
    cap_l: float
    vehicle: Vehicle
    hold_s: float = 0.0
    stuck: bool = False
    closed: bool = False
    reserved: bool = False


@dataclass(frozen=True)
class Order:
    id: str
    drop: int
    due_s: float
    kg: float
    litres: float
    bulk: bool
    rider: str | None
    picked: bool
    movable: bool


class Placement(NamedTuple):
    rider: str
    arrival_s: float


Plan = dict[str, Placement]


@dataclass
class Problem:
    riders: list[Rider]
    orders: list[Order]
    hub: int
    travel: Callable[[int, int], float]

    def rider(self, rider_id: str) -> Rider:
        return next(r for r in self.riders if r.id == rider_id)

    def allowed(self, order: Order) -> list[Rider]:
        if not order.movable and order.rider is not None:
            return [self.rider(order.rider)]
        return [
            r
            for r in self.riders
            if can_carry(r.vehicle, order.bulk)
            and (
                (not r.stuck and not r.closed and (order.bulk or not r.reserved))
                or r.id == order.rider
            )
        ]


@dataclass(frozen=True)
class _Stop:
    kind: str
    order: Order
    loc: int
    service: float


def total_lateness(problem: Problem, plan: Plan) -> float:
    due = {o.id: o.due_s for o in problem.orders}
    return sum(max(0.0, p.arrival_s - due[oid]) for oid, p in plan.items() if oid in due)


def current_plan(problem: Problem) -> Plan:
    by_rider: dict[str, list[Order]] = {}
    for order in problem.orders:
        if order.rider is not None:
            by_rider.setdefault(order.rider, []).append(order)
    return _replay_all(problem, by_rider)


def greedy(problem: Problem) -> Plan:
    by_rider: dict[str, list[Order]] = {r.id: [] for r in problem.riders}
    pending: list[Order] = []
    for order in problem.orders:
        if order.movable or order.rider is None:
            pending.append(order)
        else:
            by_rider[order.rider].append(order)
    for order in sorted(pending, key=lambda o: o.due_s):
        best: tuple[float, str] | None = None
        for rider in problem.allowed(order):
            trial = by_rider[rider.id] + [order]
            if not _fits(rider, trial):
                continue
            delta = _lateness(problem, rider, trial) - _lateness(problem, rider, by_rider[rider.id])
            if best is None or (delta, rider.id) < best:
                best = (delta, rider.id)
        if best is not None:
            by_rider[best[1]].append(order)
    return _replay_all(problem, by_rider)


def solve(problem: Problem, time_limit_ms: int = 300) -> Plan | None:
    started = time.perf_counter()
    riders, count = problem.riders, len(problem.riders)
    if not problem.orders:
        return {}
    if not riders:
        return None
    index_of = {r.id: i for i, r in enumerate(riders)}
    stops: list[_Stop] = []
    allowed: list[list[int]] = []
    pairs: list[tuple[int, int]] = []
    init_kg = [0] * count
    init_l = [0] * count
    for order in problem.orders:
        options = [index_of[r.id] for r in problem.allowed(order)]
        if not options:
            continue
        if order.picked and not order.movable:
            owner = index_of[order.rider]
            init_kg[owner] += _units(order.kg)
            init_l[owner] += _units(order.litres)
            stops.append(_Stop("drop", order, order.drop, SERVICE_S))
            allowed.append(options)
            continue
        if order.picked:
            pickup = _Stop("handover", order, problem.rider(order.rider).node, 0.0)
        else:
            pickup = _Stop("pickup", order, problem.hub, PICKUP_S)
        pairs.append((count + len(stops), count + len(stops) + 1))
        stops += [pickup, _Stop("drop", order, order.drop, SERVICE_S)]
        allowed += [options, options]
    if not stops:
        return {}
    end = count + len(stops)
    total = end + 1
    locs = [r.node for r in riders] + [s.loc for s in stops]
    services = [0.0] * count + [s.service for s in stops]
    matrix = [
        [
            0
            if end in (i, j)
            else (0 if j < count else _seconds(problem.travel(locs[i], locs[j]) + services[i]))
            for j in range(total)
        ]
        for i in range(total)
    ]
    mgr = pywrapcp.RoutingIndexManager(total, count, list(range(count)), [end] * count)
    routing = pywrapcp.RoutingModel(mgr)
    transit = routing.RegisterTransitMatrix(matrix)
    routing.SetArcCostEvaluatorOfAllVehicles(transit)
    routing.AddDimension(transit, 0, HORIZON_S, False, "T")
    clock = routing.GetDimensionOrDie("T")
    routing.AddDimension(transit, 0, HORIZON_S, False, "A")
    arrival = routing.GetDimensionOrDie("A")
    kg_demand = [0] * total
    l_demand = [0] * total
    for k, stop in enumerate(stops):
        sign = 1 if stop.kind in ("pickup", "handover") else -1
        kg_demand[count + k] = sign * _units(stop.order.kg)
        l_demand[count + k] = sign * _units(stop.order.litres)
    for name, demand, caps, init in (
        ("KG", kg_demand, [_units(r.cap_kg) for r in riders], init_kg),
        ("L", l_demand, [_units(r.cap_l) for r in riders], init_l),
    ):
        callback = routing.RegisterUnaryTransitVector(
            [
                demand[mgr.IndexToNode(i)] if i < routing.Size() else 0
                for i in range(routing.Size() + 1)
            ]
        )
        limits = [max(cap, init[v]) for v, cap in enumerate(caps)]
        routing.AddDimensionWithVehicleCapacity(callback, 0, limits, False, name)
        dim = routing.GetDimensionOrDie(name)
        for v in range(count):
            dim.CumulVar(routing.Start(v)).SetValue(init[v])
    for v, rider in enumerate(riders):
        hold = min(HORIZON_S, max(0, _seconds(rider.hold_s)))
        clock.CumulVar(routing.Start(v)).SetRange(hold, hold)
        arrival.CumulVar(routing.Start(v)).SetRange(hold, hold)
    paired = {n for pair in pairs for n in pair}
    for k, stop in enumerate(stops):
        node_index = mgr.NodeToIndex(count + k)
        routing.VehicleVar(node_index).SetValues(allowed[k])
        if (count + k) not in paired:
            pinned = not stop.order.movable and stop.order.rider is not None
            routing.AddDisjunction([node_index], PINNED_PENALTY if pinned else DROP_PENALTY)
        if stop.kind == "drop":
            arrival.SetCumulVarSoftUpperBound(node_index, 0, int(ARRIVAL_WEIGHT))
            clock.SetCumulVarSoftUpperBound(
                node_index, min(HORIZON_S, max(0, _seconds(stop.order.due_s))), LATE_WEIGHT
            )
    solver = routing.solver()
    for pickup_node, drop_node in pairs:
        ip, idr = mgr.NodeToIndex(pickup_node), mgr.NodeToIndex(drop_node)
        routing.AddDisjunction([ip, idr], DROP_PENALTY, 2)
        routing.AddPickupAndDelivery(ip, idr)
        solver.Add(routing.VehicleVar(ip) == routing.VehicleVar(idr))
        solver.Add(clock.CumulVar(ip) <= clock.CumulVar(idr))
    solution = None
    for strategy in (
        routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION,
        *FALLBACK_STRATEGIES,
    ):
        remaining = time_limit_ms - (time.perf_counter() - started) * 1000
        params = pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy = strategy
        params.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        params.time_limit.FromMilliseconds(max(MIN_SEARCH_MS, round(remaining)))
        solution = routing.SolveWithParameters(params)
        if solution is not None:
            break
    if solution is None:
        return None
    plan: Plan = {}
    for v, rider in enumerate(riders):
        sequence: list[_Stop] = []
        i = routing.Start(v)
        while not routing.IsEnd(i):
            node = mgr.IndexToNode(i)
            if count <= node < end:
                sequence.append(stops[node - count])
            i = solution.Value(routing.NextVar(i))
        plan.update(_replay(problem, rider, sequence))
    return plan


def _seconds(value: float) -> int:
    if not math.isfinite(value):
        return MAX_TRAVEL_S
    return min(MAX_TRAVEL_S, max(0, round(value)))


def _units(value: float) -> int:
    return round(value * UNIT)


def _fits(rider: Rider, orders: list[Order]) -> bool:
    kg = sum(o.kg for o in orders)
    litres = sum(o.litres for o in orders)
    return kg <= rider.cap_kg and litres <= rider.cap_l


def _stops_for(problem: Problem, rider: Rider, orders: list[Order]) -> list[_Stop]:
    kept = [o for o in orders if o.picked and o.rider == rider.id]
    handed = [o for o in orders if o.picked and o.rider != rider.id]
    fresh = [o for o in orders if not o.picked]
    stops = [_Stop("drop", o, o.drop, SERVICE_S) for o in kept]
    for order in handed:
        stops.append(_Stop("handover", order, problem.rider(order.rider).node, 0.0))
        stops.append(_Stop("drop", order, order.drop, SERVICE_S))
    stops += [_Stop("pickup", o, problem.hub, PICKUP_S) for o in fresh]
    stops += [_Stop("drop", o, o.drop, SERVICE_S) for o in fresh]
    return stops


def _replay(problem: Problem, rider: Rider, stops: list[_Stop]) -> Plan:
    clock, here, spent = rider.hold_s, rider.node, 0.0
    plan: Plan = {}
    for stop in stops:
        clock += problem.travel(here, stop.loc) + spent
        if stop.kind == "drop":
            plan[stop.order.id] = Placement(rider.id, clock)
        here, spent = stop.loc, stop.service
    return plan


def _replay_all(problem: Problem, by_rider: dict[str, list[Order]]) -> Plan:
    plan: Plan = {}
    for rider in problem.riders:
        orders = by_rider.get(rider.id, [])
        plan.update(_replay(problem, rider, _stops_for(problem, rider, orders)))
    return plan


def _lateness(problem: Problem, rider: Rider, orders: list[Order]) -> float:
    plan = _replay(problem, rider, _stops_for(problem, rider, orders))
    return total_lateness(problem, plan)
