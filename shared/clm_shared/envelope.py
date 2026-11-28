from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30), "IST")
DEFAULT_HUB_ID = "TNAGAR-01"

EVENT_TYPES = frozenset(
    {
        "rider.position",
        "rider.registered",
        "order.placed",
        "order.assigned",
        "order.picked_up",
        "order.delivered",
        "order.attempt_failed",
        "scenario.started",
        "scenario.ended",
        "command.accept_suggestion",
        "command.dismiss_suggestion",
        "command.scenario",
        "command.sim_speed",
        "command.dispatch_mode",
        "rider.geo",
        "rider.state",
        "rider.stuck",
        "rider.recovered",
        "rider.load",
        "rider.overloaded",
        "order.eta",
        "order.at_risk",
        "order.recovered",
        "speed.learned",
        "dispatch.suggestion",
        "dispatch.assignment",
        "dispatch.suggestion_closed",
        "alert",
    }
)


def _require_aware(name: str, value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must carry a timezone")


def _fmt_sim(ts: datetime) -> str:
    return ts.astimezone(IST).isoformat()


def _fmt_wall(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Event:
    type: str
    sim_ts: datetime
    wall_ts: datetime
    hub_id: str = DEFAULT_HUB_ID
    rider_id: str | None = None
    order_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    v: int = 1

    def __post_init__(self) -> None:
        if self.type not in EVENT_TYPES:
            raise ValueError(f"unknown event type: {self.type!r}")
        _require_aware("sim_ts", self.sim_ts)
        _require_aware("wall_ts", self.wall_ts)

    def key(self) -> str:
        return self.rider_id or self.order_id or self.hub_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": self.v,
            "type": self.type,
            "sim_ts": _fmt_sim(self.sim_ts),
            "wall_ts": _fmt_wall(self.wall_ts),
            "hub_id": self.hub_id,
            "rider_id": self.rider_id,
            "order_id": self.order_id,
            "data": self.data,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), separators=(",", ":"))

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Event:
        return cls(
            v=raw.get("v", 1),
            type=raw["type"],
            sim_ts=datetime.fromisoformat(raw["sim_ts"]),
            wall_ts=datetime.fromisoformat(raw["wall_ts"]),
            hub_id=raw["hub_id"],
            rider_id=raw.get("rider_id"),
            order_id=raw.get("order_id"),
            data=raw.get("data") or {},
        )

    @classmethod
    def from_json(cls, raw: str | bytes) -> Event:
        return cls.from_dict(json.loads(raw))


def make_event(
    type: str,
    sim_ts: datetime,
    *,
    hub_id: str = DEFAULT_HUB_ID,
    rider_id: str | None = None,
    order_id: str | None = None,
    data: dict[str, Any] | None = None,
    wall_ts: datetime | None = None,
) -> Event:
    return Event(
        type=type,
        sim_ts=sim_ts,
        wall_ts=wall_ts or datetime.now(UTC),
        hub_id=hub_id,
        rider_id=rider_id,
        order_id=order_id,
        data=data or {},
    )
