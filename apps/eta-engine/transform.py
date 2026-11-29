from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from networkx import NetworkXNoPath

from clm_shared.derive import derive
from clm_shared.envelope import IST, Event
from clm_shared.geo import haversine_m
from clm_shared.places import (
    ANNA_SALAI_BUFFER_M,
    ANNA_SALAI_POLYLINE,
    HUB,
    Hub,
    in_anna_salai_corridor,
)
from clm_shared.policy import (
    AT_RISK_MARGIN_S,
    DEFAULT_JAM_FACTOR,
    NOT_HOME_EXTRA_S,
    OVERLOAD_WAIT_S,
    PACK_S,
    RECOVER_BAND_S,
    SERVICE_S,
    STUCK_HOLD_S,
)
from clm_shared.roads import RoadNetwork, Route
from clm_shared.speed import RAIN_MULTIPLIER, free_flow_kmh, normalize_road_class, speed_kmh

EWMA_ALPHA = 0.2
MIN_LEARN_KMH = 2.0
RECALC_S = 5.0
EMIT_DELTA_S = 30.0
EMIT_EVERY_S = 30.0
LEARNED_EVERY_S = 60.0
FALLBACK_KMH = 15.0
CIRCUITY = 1.3
CACHE_LIMIT = 4000


@dataclass
class _Order:
    drop: tuple[float, float]
    promise: datetime
    placed: datetime
    rider: str | None = None
    seq: int = 0
    picked: datetime | None = None
    last_eta: datetime | None = None
    last_emit: datetime | None = None
    at_risk: bool = False


@dataclass
class _Rider:
    lat: float
    lon: float
    node: int
    stuck_since: datetime | None = None
    overloaded: bool = False
    last_calc: datetime | None = None


@dataclass
class _Totals:
    free: float = 0.0
    jammed: float = 0.0
    final: float = 0.0


class _Learner:
    def __init__(self) -> None:
        self._speeds: dict[tuple[str, int], list[float]] = {}
        self._last_emit: dict[str, datetime] = {}

    def kmh(self, road_class: str, hour: int) -> float:
        entry = self._speeds.get((road_class, hour))
        return entry[0] if entry else speed_kmh(road_class, hour)

    def observe(self, road_class: str, hour: int, kmh: float) -> tuple[float, int]:
        entry = self._speeds.setdefault((road_class, hour), [speed_kmh(road_class, hour), 0])
        entry[0] = (1 - EWMA_ALPHA) * entry[0] + EWMA_ALPHA * kmh
        entry[1] += 1
        return entry[0], int(entry[1])

    def due(self, road_class: str, now: datetime) -> bool:
        last = self._last_emit.get(road_class)
        if last is not None and (now - last).total_seconds() < LEARNED_EVERY_S:
            return False
        self._last_emit[road_class] = now
        return True


class EtaEngine:
    def __init__(self, network: RoadNetwork, hub: Hub = HUB) -> None:
        self._net = network
        self._hub_node = network.nearest_node(hub.lat, hub.lon)
        self._learner = _Learner()
        self._orders: dict[str, _Order] = {}
        self._riders: dict[str, _Rider] = {}
        self._seq = 0
        self._rain = False
        self._jam: float | None = None
        self._not_home = False
        self._corridor: set[tuple[int, int]] | None = None
        self._routes: dict[tuple, Route | None] = {}

    def handle(self, event: Event) -> list[Event]:
        match event.type:
            case "rider.position":
                return self._on_position(event)
            case "order.placed":
                data = event.data
                self._orders[event.order_id] = _Order(
                    drop=(data["drop"]["lat"], data["drop"]["lon"]),
                    promise=datetime.fromisoformat(data["promise_ts"]),
                    placed=event.sim_ts,
                )
            case "order.assigned":
                return self._on_assigned(event)
            case "order.picked_up":
                order = self._orders.get(event.order_id)
                if order is not None:
                    order.picked = event.sim_ts
                    return self._refresh([order.rider], event)
            case "order.delivered" | "order.attempt_failed":
                order = self._orders.pop(event.order_id, None)
                if order is not None:
                    return self._refresh([order.rider], event)
            case "rider.stuck":
                self._set_stuck(event.rider_id, datetime.fromisoformat(event.data["since_ts"]))
                return self._refresh([event.rider_id], event)
            case "rider.recovered":
                self._set_stuck(event.rider_id, None)
                return self._refresh([event.rider_id], event)
            case "rider.load":
                return self._on_load(event)
            case "scenario.started" | "scenario.ended":
                self._on_scenario(event)
                return self._refresh(list(self._riders), event)
        return []

    def _set_stuck(self, rider_id: str, since: datetime | None) -> None:
        rider = self._riders.get(rider_id)
        if rider is not None:
            rider.stuck_since = since

    def _on_load(self, event: Event) -> list[Event]:
        rider = self._riders.get(event.rider_id)
        flag = bool(event.data.get("overloaded"))
        if rider is None or rider.overloaded == flag:
            return []
        rider.overloaded = flag
        return self._refresh([event.rider_id], event)

    def _on_scenario(self, event: Event) -> None:
        name, started = event.data.get("name"), event.type == "scenario.started"
        if name == "rain":
            self._rain = started
        elif name == "not_home":
            self._not_home = started
        elif name == "jam":
            params = event.data.get("params") or {}
            factor = params.get("factor", params.get("jam_factor", DEFAULT_JAM_FACTOR))
            self._jam = float(factor) if started else None

    def _on_assigned(self, event: Event) -> list[Event]:
        order = self._orders.get(event.order_id)
        if order is None:
            return []
        previous = order.rider
        order.rider = event.data.get("rider_id") or event.rider_id
        self._seq += 1
        order.seq = self._seq
        return self._refresh([previous, order.rider], event)

    def _on_position(self, event: Event) -> list[Event]:
        data = event.data
        lat, lon = data["lat"], data["lon"]
        rider = self._riders.get(event.rider_id)
        node = self._net.nearest_node(lat, lon)
        if rider is None:
            rider = self._riders[event.rider_id] = _Rider(lat, lon, node)
        else:
            rider.lat, rider.lon, rider.node = lat, lon, node
        out = self._learn(event)
        due = (
            rider.last_calc is None or (event.sim_ts - rider.last_calc).total_seconds() >= RECALC_S
        )
        if due:
            out += self._refresh([event.rider_id], event)
        return out

    def _learn(self, event: Event) -> list[Event]:
        data = event.data
        kmh = float(data.get("speed_kmh", 0.0))
        road_class = data.get("road_class")
        if kmh < MIN_LEARN_KMH or not road_class:
            return []
        road_class = normalize_road_class(road_class)
        hour = event.sim_ts.astimezone(IST).hour
        if self._rain:
            kmh /= RAIN_MULTIPLIER
        if self._jam and in_anna_salai_corridor(data["lat"], data["lon"]):
            kmh /= self._jam
        learned, samples = self._learner.observe(road_class, hour, kmh)
        if not self._learner.due(road_class, event.sim_ts):
            return []
        payload = {"road_class": road_class, "hour": hour, "kmh": round(learned, 1)}
        payload["samples"] = samples
        return [derive(event, "speed.learned", data=payload)]

    def _refresh(self, rider_ids: list[str | None], event: Event) -> list[Event]:
        out: list[Event] = []
        for rider_id in dict.fromkeys(r for r in rider_ids if r):
            rider = self._riders.get(rider_id)
            if rider is not None:
                rider.last_calc = event.sim_ts
                out += self._evaluate(event, rider_id, rider)
        return out

    def _evaluate(self, event: Event, rider_id: str, rider: _Rider) -> list[Event]:
        now = event.sim_ts
        plan = sorted(
            ((oid, o) for oid, o in self._orders.items() if o.rider == rider_id),
            key=lambda item: (item[1].picked is None, item[1].seq),
        )
        out: list[Event] = []
        totals, node, hub_done = _Totals(), rider.node, False
        for index, (order_id, order) in enumerate(plan):
            if order.picked is None and not hub_done:
                self._leg(totals, node, self._hub_node, now)
                node, hub_done = self._hub_node, True
            drop_node = self._net.nearest_node(*order.drop)
            self._leg(totals, node, drop_node, now)
            node = drop_node
            out += self._report(event, order_id, order, rider_id, rider, index, totals)
        return out

    def _report(
        self,
        event: Event,
        order_id: str,
        order: _Order,
        rider_id: str,
        rider: _Rider,
        index: int,
        totals: _Totals,
    ) -> list[Event]:
        now = event.sim_ts
        stuck = 0.0
        if rider.stuck_since is not None:
            stuck = (now - rider.stuck_since).total_seconds() + STUCK_HOLD_S
        overload = OVERLOAD_WAIT_S if rider.overloaded and order.picked is None else 0.0
        not_home = NOT_HOME_EXTRA_S * (index + 1) if self._not_home else 0.0
        backlog = ((order.picked or now) - order.placed).total_seconds() - PACK_S
        causes = {
            "traffic": totals.jammed - totals.free,
            "stuck": stuck,
            "overload": overload,
            "backlog": backlog,
            "rain": totals.final - totals.jammed,
            "not_home": not_home,
        }
        ranked = sorted(
            ((name, round(sec)) for name, sec in causes.items() if round(sec) > 0),
            key=lambda item: -item[1],
        )
        total_s = totals.final + SERVICE_S * index + stuck + overload + not_home
        eta = now + timedelta(seconds=round(total_s))
        slack = round((order.promise - eta).total_seconds())
        margin = AT_RISK_MARGIN_S + (RECOVER_BAND_S if order.at_risk else 0.0)
        at_risk = slack < margin
        cause_list = [{"cause": name, "seconds": sec} for name, sec in ranked]
        out: list[Event] = []
        edge_data = {"slack_s": slack}
        if at_risk and not order.at_risk:
            out.append(
                derive(
                    event,
                    "order.at_risk",
                    rider_id=rider_id,
                    order_id=order_id,
                    data={**edge_data, "causes": cause_list},
                )
            )
        elif not at_risk and order.at_risk:
            out.append(
                derive(
                    event, "order.recovered", rider_id=rider_id, order_id=order_id, data=edge_data
                )
            )
        edge = at_risk != order.at_risk
        order.at_risk = at_risk
        moved = order.last_eta is None or abs((eta - order.last_eta).total_seconds()) > EMIT_DELTA_S
        stale = order.last_emit is None or (now - order.last_emit).total_seconds() >= EMIT_EVERY_S
        if edge or moved or stale:
            order.last_eta, order.last_emit = eta, now
            out.append(
                derive(
                    event,
                    "order.eta",
                    rider_id=rider_id,
                    order_id=order_id,
                    data={
                        "eta_ts": eta.astimezone(IST).isoformat(),
                        "promise_ts": order.promise.astimezone(IST).isoformat(),
                        "slack_s": slack,
                        "at_risk": at_risk,
                        "causes": cause_list,
                    },
                )
            )
        return out

    def _leg(self, totals: _Totals, src: int, dst: int, now: datetime) -> None:
        route = self._route(src, dst, now)
        hour = now.astimezone(IST).hour
        if route is None:
            dist = haversine_m(*self._net.latlon(src), *self._net.latlon(dst)) * CIRCUITY
            secs = dist / (FALLBACK_KMH / 3.6)
            totals.free += secs
            totals.jammed += secs
            totals.final += secs
            return
        corridor = self._corridor_edges() if self._jam else ()
        for i, leg in enumerate(route.legs):
            totals.free += leg.len_m / (free_flow_kmh(leg.road_class) / 3.6)
            base = leg.len_m / (self._learner.kmh(leg.road_class, hour) / 3.6)
            if self._jam and (route.nodes[i], route.nodes[i + 1]) in corridor:
                base /= self._jam
            totals.jammed += base
            totals.final += base / RAIN_MULTIPLIER if self._rain else base

    def _route(self, src: int, dst: int, now: datetime) -> Route | None:
        key = (src, dst, int(now.timestamp() // 60), self._rain, self._jam)
        if key in self._routes:
            return self._routes[key]
        if len(self._routes) > CACHE_LIMIT:
            self._routes.clear()
        jam_edges = None
        if self._jam:
            jam_edges = dict.fromkeys(self._corridor_edges(), self._jam)
        try:
            route = self._net.route(src, dst, now.astimezone(IST).hour, self._rain, jam_edges)
        except NetworkXNoPath:
            route = None
        self._routes[key] = route
        return route

    def _corridor_edges(self) -> set[tuple[int, int]]:
        if self._corridor is None:
            self._corridor = self._net.edges_near_polyline(ANNA_SALAI_POLYLINE, ANNA_SALAI_BUFFER_M)
        return self._corridor
