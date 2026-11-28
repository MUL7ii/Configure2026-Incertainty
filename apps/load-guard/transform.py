from __future__ import annotations

from dataclasses import dataclass

from clm_shared.derive import derive
from clm_shared.envelope import Event
from clm_shared.fleet import Vehicle, can_carry


@dataclass(frozen=True)
class _Order:
    kg: float
    litres: float
    bulk: bool


@dataclass
class _Rider:
    vehicle: Vehicle
    last_load: dict | None = None
    last_overload: tuple | None = None


class LoadGuard:
    def __init__(self) -> None:
        self._orders: dict[str, _Order] = {}
        self._owner: dict[str, str] = {}
        self._riders: dict[str, _Rider] = {}

    def handle(self, event: Event) -> list[Event]:
        match event.type:
            case "rider.registered":
                data = event.data
                vehicle = Vehicle(data["vehicle"], data["cap_kg"], data["cap_l"])
                known = self._riders.get(event.rider_id)
                if known is None:
                    self._riders[event.rider_id] = _Rider(vehicle)
                else:
                    known.vehicle = vehicle
                return self._report(event, [event.rider_id])
            case "order.placed":
                data = event.data
                self._orders[event.order_id] = _Order(
                    data["weight_kg"], data["volume_l"], bool(data.get("bulk"))
                )
                return self._report(event, [self._owner.get(event.order_id)])
            case "order.assigned":
                previous = self._owner.get(event.order_id)
                rider_id = event.data.get("rider_id") or event.rider_id
                self._owner[event.order_id] = rider_id
                return self._report(event, [previous, rider_id])
            case "order.delivered" | "order.attempt_failed":
                previous = self._owner.pop(event.order_id, None)
                return self._report(event, [previous])
        return []

    def _report(self, event: Event, rider_ids: list[str | None]) -> list[Event]:
        out: list[Event] = []
        for rider_id in dict.fromkeys(r for r in rider_ids if r):
            rider = self._riders.get(rider_id)
            if rider is not None:
                out += self._evaluate(event, rider_id, rider)
        return out

    def _evaluate(self, event: Event, rider_id: str, rider: _Rider) -> list[Event]:
        order_ids = sorted(o for o, r in self._owner.items() if r == rider_id and o in self._orders)
        carried = [self._orders[o] for o in order_ids]
        kg = round(sum(o.kg for o in carried), 3)
        litres = round(sum(o.litres for o in carried), 3)
        cap = rider.vehicle
        kg_over = round(max(0.0, kg - cap.cap_kg), 3)
        l_over = round(max(0.0, litres - cap.cap_l), 3)
        mismatched = [o for o in order_ids if not can_carry(cap, self._orders[o].bulk)]
        overloaded = bool(kg_over or l_over or mismatched)
        load = {
            "kg": kg,
            "l": litres,
            "cap_kg": cap.cap_kg,
            "cap_l": cap.cap_l,
            "overloaded": overloaded,
        }
        out: list[Event] = []
        if load != rider.last_load:
            rider.last_load = load
            out.append(derive(event, "rider.load", rider_id=rider_id, data=load))
        signature = (kg_over, l_over, tuple(order_ids)) if overloaded else None
        if signature != rider.last_overload:
            rider.last_overload = signature
            if overloaded:
                data = {"kg_over": kg_over, "l_over": l_over, "orders": order_ids}
                out.append(derive(event, "rider.overloaded", rider_id=rider_id, data=data))
        return out
