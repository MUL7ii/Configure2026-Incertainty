from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

from clm_shared.envelope import IST, Event, make_event

ROOT = Path(__file__).resolve().parents[1]
SIM = datetime(2026, 11, 29, 12, 0, 0, tzinfo=IST)
WALL = datetime(2026, 11, 29, 6, 30, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return SIM + timedelta(seconds=seconds)


def ev(
    type: str, t: float, rider: str | None = None, order: str | None = None, **data: Any
) -> Event:
    return make_event(type, at(t), rider_id=rider, order_id=order, data=data, wall_ts=WALL)


def load_app(name: str, module: str = "transform") -> ModuleType:
    folder = ROOT / "apps" / name
    sys.path.insert(0, str(folder))
    try:
        for stale in ("transform", "solver"):
            sys.modules.pop(stale, None)
        loaded = importlib.import_module(module)
    finally:
        sys.path.remove(str(folder))
        for stale in ("transform", "solver"):
            sys.modules.pop(stale, None)
    return loaded


def offset(
    lat: float, lon: float, north_m: float = 0.0, east_m: float = 0.0
) -> tuple[float, float]:
    from math import cos, radians

    return lat + north_m / 111_195.0, lon + east_m / (111_195.0 * cos(radians(lat)))
