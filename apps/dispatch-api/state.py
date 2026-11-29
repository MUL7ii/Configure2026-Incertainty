from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from clm_shared.envelope import IST, Event
from clm_shared.places import HUB

HUB_NAME = "T. Nagar"
RETAIN_CLOSED = timedelta(minutes=30)
PRUNE_EVERY = timedelta(seconds=10)
OPEN = ("assigned", "picked_up")
MAX_ALERTS = 50
DEFAULT_SIM_SPEED = 5
RESTART_GAP = timedelta(hours=1)


def _pct(total: int, late: int) -> float:
    return round(100.0 * (total - late) / total, 1) if total else 100.0


class SnapshotState:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._listeners: list[Callable[[Event], None]] = []
        self._events_seen = 0
        self._sim_speed: float = DEFAULT_SIM_SPEED
        self._reset()

    def _reset(self) -> None:
        self._riders: dict[str, dict[str, Any]] = {}
        self._orders: dict[str, dict[str, Any]] = {}
        self._closed_at: dict[str, datetime] = {}
        self._suggestions: dict[str, dict[str, Any]] = {}
        self._alerts: deque[dict[str, Any]] = deque(maxlen=MAX_ALERTS)
        self._scenarios: list[str] = []
        self._speeds: dict[str, dict[str, float]] = {}
        self._delivered = 0
        self._late = 0
        self._split: dict[str, list[int]] = {"naive": [0, 0], "auto": [0, 0]}
        self._sim_ts: datetime | None = None
        self._pruned_at: datetime | None = None
        self._mode = "suggest"

    def add_listener(self, listener: Callable[[Event], None]) -> None:
        self._listeners.append(listener)

    def apply(self, event: Event) -> None:
        with self._lock:
            self._events_seen += 1
            self._fold(event)
        for listener in self._listeners:
            listener(event)

    def apply_local(self, event: Event) -> None:
        with self._lock:
            self._fold(event)

    def sim_now(self) -> datetime:
        with self._lock:
            return self._sim_ts or datetime.now(IST)

    def health(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "last_event_ts": self._sim_ts.astimezone(IST).isoformat() if self._sim_ts else None,
                "events_seen": self._events_seen,
            }

    def _advance_clock(self, ts: datetime) -> None:
        if self._sim_ts is not None and ts < self._sim_ts - RESTART_GAP:
            self._reset()
        self._sim_ts = max(self._sim_ts or ts, ts)

    def _fold(self, event: Event) -> None:
        if not event.type.startswith("command."):
            self._advance_clock(event.sim_ts)
        handler = getattr(self, "_on_" + event.type.replace(".", "_"), None)
        if handler is not None:
            handler(event)
        self._prune()

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            sim_ts = self.sim_now()
            carried: dict[str, list[str]] = {}
            for order in self._orders.values():
                if order["status"] in OPEN and order["rider_id"]:
                    carried.setdefault(order["rider_id"], []).append(order["order_id"])
            return {
                "sim_ts": sim_ts.astimezone(IST).isoformat(),
                "mode": self._mode,
                "sim_speed": self._sim_speed,
                "hub": {"hub_id": HUB.id, "lat": HUB.lat, "lon": HUB.lon, "name": HUB_NAME},
                "kpis": self._kpis(carried),
                "naive_vs_auto": self._naive_vs_auto(),
                "riders": [
                    dict(r, orders=carried.get(r["rider_id"], [])) for r in self._riders.values()
                ],
                "orders": [
                    dict(o, drop=dict(o["drop"]), causes=list(o["causes"]))
                    for o in self._orders.values()
                ],
                "suggestions": [
                    dict(s, moves=[dict(m) for m in s["moves"]], explain=dict(s["explain"]))
                    for s in self._suggestions.values()
                ],
                "alerts": [dict(a, refs=dict(a["refs"])) for a in self._alerts],
                "scenarios_active": list(self._scenarios),
                "learned_speeds": {k: dict(v) for k, v in self._speeds.items()},
            }

    def _rider(self, rider_id: str) -> dict[str, Any]:
        rider = self._riders.get(rider_id)
        if rider is None:
            rider = self._riders[rider_id] = {
                "rider_id": rider_id,
                "vehicle": "bike",
                "cap_kg": 12,
                "cap_l": 40,
                "lat": None,
                "lon": None,
                "speed_kmh": 0.0,
                "heading": 0,
                "road_class": None,
                "state": "idle",
                "stuck": False,
                "stuck_since": None,
                "load_kg": 0.0,
                "load_l": 0.0,
                "overloaded": False,
                "battery_pct": None,
            }
        return rider

    def _on_rider_registered(self, event: Event) -> None:
        d = event.data
        self._rider(event.rider_id).update(
            vehicle=d["vehicle"], cap_kg=d["cap_kg"], cap_l=d["cap_l"]
        )

    def _on_rider_position(self, event: Event) -> None:
        d = event.data
        self._rider(event.rider_id).update(
            lat=d["lat"],
            lon=d["lon"],
            speed_kmh=d["speed_kmh"],
            heading=d["heading"],
            road_class=d.get("road_class"),
            battery_pct=d.get("battery_pct"),
        )

    def _on_rider_state(self, event: Event) -> None:
        self._rider(event.rider_id)["state"] = event.data["state"]

    def _on_rider_stuck(self, event: Event) -> None:
        self._rider(event.rider_id).update(
            stuck=True, stuck_since=event.data.get("since_ts") or event.sim_ts.isoformat()
        )

    def _on_rider_recovered(self, event: Event) -> None:
        self._rider(event.rider_id).update(stuck=False, stuck_since=None)

    def _on_rider_load(self, event: Event) -> None:
        d = event.data
        rider = self._rider(event.rider_id)
        rider.update(load_kg=d["kg"], load_l=d["l"], overloaded=bool(d["overloaded"]))
        rider["cap_kg"] = d.get("cap_kg", rider["cap_kg"])
        rider["cap_l"] = d.get("cap_l", rider["cap_l"])

    def _on_rider_overloaded(self, event: Event) -> None:
        self._rider(event.rider_id)["overloaded"] = True

    def _order(self, order_id: str) -> dict[str, Any]:
        order = self._orders.get(order_id)
        if order is None:
            order = self._orders[order_id] = {
                "order_id": order_id,
                "status": "placed",
                "rider_id": None,
                "locality": None,
                "drop": {"lat": None, "lon": None},
                "placed_ts": None,
                "promise_ts": None,
                "eta_ts": None,
                "slack_s": None,
                "at_risk": False,
                "causes": [],
                "weight_kg": 0.0,
                "volume_l": 0.0,
                "bulk": False,
                "assigned_by": None,
            }
        return order

    def _on_order_placed(self, event: Event) -> None:
        d = event.data
        self._order(event.order_id).update(
            drop=dict(d["drop"]),
            locality=d.get("locality"),
            placed_ts=event.sim_ts.isoformat(),
            promise_ts=d["promise_ts"],
            weight_kg=d["weight_kg"],
            volume_l=d["volume_l"],
            bulk=bool(d.get("bulk", False)),
        )

    def _on_order_assigned(self, event: Event) -> None:
        rider_id = event.data.get("rider_id") or event.rider_id
        order = self._order(event.order_id)
        order["rider_id"] = rider_id
        order["assigned_by"] = event.data.get("by")
        self._closed_at.pop(event.order_id, None)
        if order["status"] != "picked_up":
            order["status"] = "assigned"
        self._rider(rider_id)

    def _on_order_picked_up(self, event: Event) -> None:
        order = self._order(event.order_id)
        order["status"] = "picked_up"
        order["rider_id"] = event.data.get("rider_id") or event.rider_id or order["rider_id"]

    def _close(self, event: Event, status: str) -> None:
        order = self._order(event.order_id)
        order.update(status=status, at_risk=False)
        self._closed_at[event.order_id] = event.sim_ts

    def _on_order_delivered(self, event: Event) -> None:
        order = self._order(event.order_id)
        if order["status"] != "delivered":
            late = order["promise_ts"] is not None and event.sim_ts > datetime.fromisoformat(
                order["promise_ts"]
            )
            group = self._split["naive" if order["assigned_by"] == "naive" else "auto"]
            self._delivered += 1
            group[0] += 1
            if late:
                self._late += 1
                group[1] += 1
        self._close(event, "delivered")

    def _on_order_attempt_failed(self, event: Event) -> None:
        self._close(event, "failed")

    def _on_order_eta(self, event: Event) -> None:
        d = event.data
        self._order(event.order_id).update(
            eta_ts=d["eta_ts"],
            promise_ts=d.get("promise_ts") or self._order(event.order_id)["promise_ts"],
            slack_s=d["slack_s"],
            at_risk=bool(d["at_risk"]),
            causes=list(d.get("causes", [])),
        )

    def _on_order_at_risk(self, event: Event) -> None:
        d = event.data
        self._order(event.order_id).update(
            slack_s=d["slack_s"], at_risk=True, causes=list(d.get("causes", []))
        )

    def _on_order_recovered(self, event: Event) -> None:
        self._order(event.order_id).update(slack_s=event.data["slack_s"], at_risk=False)

    def _kpis(self, carried: dict[str, list[str]]) -> dict[str, Any]:
        open_orders = [o for o in self._orders.values() if o["status"] in ("placed", *OPEN)]
        stuck = sum(1 for r in self._riders.values() if r["stuck"])
        active = sum(
            1 for r in self._riders.values() if not r["stuck"] and r["rider_id"] in carried
        )
        return {
            "on_time_pct": _pct(self._delivered, self._late),
            "delivered": self._delivered,
            "late": self._late,
            "open_orders": len(open_orders),
            "at_risk": sum(1 for o in open_orders if o["at_risk"]),
            "riders_active": active,
            "riders_idle": len(self._riders) - active - stuck,
            "riders_stuck": stuck,
            "overloaded": sum(1 for r in self._riders.values() if r["overloaded"]),
        }

    def _naive_vs_auto(self) -> dict[str, float] | None:
        naive, auto = self._split["naive"], self._split["auto"]
        if not naive[0] or not auto[0]:
            return None
        return {
            "naive_on_time_pct": _pct(*naive),
            "auto_on_time_pct": _pct(*auto),
        }

    def _prune(self) -> None:
        now = self._sim_ts
        if now is None or (self._pruned_at and now - self._pruned_at < PRUNE_EVERY):
            return
        self._pruned_at = now
        for order_id, closed in list(self._closed_at.items()):
            if now - closed > RETAIN_CLOSED:
                del self._closed_at[order_id]
                self._orders.pop(order_id, None)

    def _on_dispatch_suggestion(self, event: Event) -> None:
        d = event.data
        self._suggestions[d["suggestion_id"]] = {
            "suggestion_id": d["suggestion_id"],
            "kind": d["kind"],
            "moves": [dict(m) for m in d["moves"]],
            "saves_s": d["saves_s"],
            "reason": d.get("reason", ""),
            "explain": dict(d["explain"]),
            "created_ts": event.sim_ts.isoformat(),
        }

    def _on_dispatch_suggestion_closed(self, event: Event) -> None:
        self._suggestions.pop(event.data["suggestion_id"], None)

    _on_command_accept_suggestion = _on_dispatch_suggestion_closed
    _on_command_dismiss_suggestion = _on_dispatch_suggestion_closed

    def _on_dispatch_assignment(self, event: Event) -> None:
        self._mode = event.data.get("mode", self._mode)

    def _on_command_dispatch_mode(self, event: Event) -> None:
        self._mode = event.data["mode"]

    def _on_command_sim_speed(self, event: Event) -> None:
        self._sim_speed = event.data["factor"]

    def _on_alert(self, event: Event) -> None:
        d = event.data
        self._alerts.append(
            {
                "alert_id": d["alert_id"],
                "severity": d["severity"],
                "code": d["code"],
                "message": d["message"],
                "refs": dict(d.get("refs") or {}),
                "sim_ts": event.sim_ts.isoformat(),
            }
        )

    def _on_scenario_started(self, event: Event) -> None:
        if event.data["name"] not in self._scenarios:
            self._scenarios.append(event.data["name"])

    def _on_scenario_ended(self, event: Event) -> None:
        if event.data["name"] in self._scenarios:
            self._scenarios.remove(event.data["name"])

    def _on_speed_learned(self, event: Event) -> None:
        d = event.data
        self._speeds.setdefault(d["road_class"], {})[str(d["hour"])] = d["kmh"]
