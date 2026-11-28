from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time

from clm_shared.envelope import IST

DEFAULT_START = "11:30"
DEFAULT_CLOSE = "23:00"
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})$")


@dataclass(frozen=True)
class SimConfig:
    seed: int
    speed: float
    start: datetime
    rider_count: int
    close_at: time | None = None

    @property
    def open_at(self) -> time:
        return self.start.time()

    @classmethod
    def from_env(cls, env: Mapping[str, str], now: datetime) -> SimConfig:
        return cls(
            seed=int(env.get("SIM_SEED", 42)),
            speed=float(env.get("SIM_SPEED", 5)),
            start=_parse_start(env.get("SIM_START") or DEFAULT_START, now),
            rider_count=int(env.get("RIDER_COUNT", 15)),
            close_at=_parse_close(env.get("SIM_CLOSE") or DEFAULT_CLOSE),
        )


def _parse_close(raw: str) -> time | None:
    if raw.strip().lower() == "off":
        return None
    clock = _CLOCK.match(raw.strip())
    if not clock:
        raise ValueError(f"SIM_CLOSE must be HH:MM or off, got {raw!r}")
    return time(int(clock[1]), int(clock[2]))


def _parse_start(raw: str, now: datetime) -> datetime:
    clock = _CLOCK.match(raw)
    if clock:
        hour, minute = int(clock[1]), int(clock[2])
        return now.astimezone(IST).replace(hour=hour, minute=minute, second=0, microsecond=0)
    start = datetime.fromisoformat(raw)
    return start if start.tzinfo else start.replace(tzinfo=IST)
