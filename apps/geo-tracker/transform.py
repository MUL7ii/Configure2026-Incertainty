from __future__ import annotations

from dataclasses import dataclass, field

from clm_shared.derive import derive
from clm_shared.envelope import Event
from clm_shared.geo import haversine_m
from clm_shared.places import HUB, Hub

ENTER_M = 60.0
EXIT_M = 90.0
IDLE_KMH = 2.0
HUB_ZONE = "hub"


@dataclass
class _Rider:
    inside: set[str] = field(default_factory=set)
    state: str | None = None


class GeoTracker:
    def __init__(self, hub: Hub = HUB) -> None:
        self._hub = hub
        self._drops: dict[str, tuple[float, float]] = {}
        self._owner: dict[str, str] = {}
        self._riders: dict[str, _Rider] = {}

    def handle(self, event: Event) -> list[Event]:
        match event.type:
            case "order.placed":
                drop = event.data["drop"]
                self._drops[event.order_id] = (drop["lat"], drop["lon"])
            case "order.assigned":
                self._assign(event.order_id, event.data.get("rider_id") or event.rider_id)
            case "order.delivered" | "order.attempt_failed":
                self._release(event.order_id)
                self._drops.pop(event.order_id, None)
            case "rider.position":
                return self._on_position(event)
        return []

    def _assign(self, order_id: str, rider_id: str | None) -> None:
        self._release(order_id)
        if rider_id:
            self._owner[order_id] = rider_id

    def _release(self, order_id: str) -> None:
        rider_id = self._owner.pop(order_id, None)
        if rider_id in self._riders:
            self._riders[rider_id].inside.discard(_drop_zone(order_id))

    def _on_position(self, event: Event) -> list[Event]:
        rider_id = event.rider_id
        rider = self._riders.setdefault(rider_id, _Rider())
        lat, lon = event.data["lat"], event.data["lon"]
        out: list[Event] = []
        for zone, (zlat, zlon), order_id in self._zones(rider_id):
            dist = haversine_m(lat, lon, zlat, zlon)
            if zone in rider.inside and dist > EXIT_M:
                rider.inside.discard(zone)
                out.append(self._geo(event, "exit", order_id))
            elif zone not in rider.inside and dist <= ENTER_M:
                rider.inside.add(zone)
                out.append(self._geo(event, "enter", order_id))
        state = self._state(rider, event.data.get("speed_kmh", 0.0))
        if state != rider.state:
            rider.state = state
            out.append(derive(event, "rider.state", rider_id=rider_id, data={"state": state}))
        return out

    def _zones(self, rider_id: str):
        yield HUB_ZONE, (self._hub.lat, self._hub.lon), None
        for order_id in sorted(o for o, r in self._owner.items() if r == rider_id):
            if order_id in self._drops:
                yield _drop_zone(order_id), self._drops[order_id], order_id

    @staticmethod
    def _state(rider: _Rider, speed_kmh: float) -> str:
        if HUB_ZONE in rider.inside:
            return "at_hub"
        if rider.inside:
            return "at_drop"
        return "idle" if speed_kmh < IDLE_KMH else "moving"

    @staticmethod
    def _geo(event: Event, kind: str, order_id: str | None) -> Event:
        data = {"event": kind, "zone": "hub" if order_id is None else "drop"}
        if order_id is not None:
            data["order_id"] = order_id
        return derive(event, "rider.geo", rider_id=event.rider_id, order_id=order_id, data=data)


def _drop_zone(order_id: str) -> str:
    return f"drop:{order_id}"
