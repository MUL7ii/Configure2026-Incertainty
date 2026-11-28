from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from clm_shared.envelope import IST

DEFAULT_START = "11:30"
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})$")


@dataclass(frozen=True)
class SimConfig:
    seed: int
    speed: float
    start: datetime
    rider_count: int

    @classmethod
    def from_env(cls, env: Mapping[str, str], now: datetime) -> SimConfig:
        return cls(
            seed=int(env.get("SIM_SEED", 42)),
            speed=float(env.get("SIM_SPEED", 5)),
            start=_parse_start(env.get("SIM_START") or DEFAULT_START, now),
            rider_count=int(env.get("RIDER_COUNT", 15)),
        )


def _parse_start(raw: str, now: datetime) -> datetime:
    clock = _CLOCK.match(raw)
    if clock:
        hour, minute = int(clock[1]), int(clock[2])
        return now.astimezone(IST).replace(hour=hour, minute=minute, second=0, microsecond=0)
    start = datetime.fromisoformat(raw)
    return start if start.tzinfo else start.replace(tzinfo=IST)
