from __future__ import annotations

from typing import Any

from .envelope import Event


def derive(
    src: Event,
    type: str,
    *,
    rider_id: str | None = None,
    order_id: str | None = None,
    data: dict[str, Any] | None = None,
) -> Event:
    return Event(
        type=type,
        sim_ts=src.sim_ts,
        wall_ts=src.wall_ts,
        hub_id=src.hub_id,
        rider_id=rider_id,
        order_id=order_id,
        data=data or {},
    )
