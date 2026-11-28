from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

DURATIONS: Final = {
    "rain": timedelta(minutes=30),
    "jam": timedelta(minutes=20),
    "puncture": timedelta(minutes=12),
    "lunch_surge": timedelta(minutes=15),
}
DEFAULT_PUNCTURE_RIDER: Final = "R7"
NOT_HOME_DROPS: Final = 3
JAM_FACTOR: Final = 0.35
NAMES: Final = frozenset({*DURATIONS, "not_home"})


@dataclass
class Scenario:
    name: str
    params: dict[str, Any]
    ends_at: datetime | None = None
    rider_id: str | None = None
    drops_left: int = 0

    @property
    def key(self) -> str:
        return f"{self.name}:{self.rider_id}" if self.rider_id else self.name


@dataclass
class ScenarioBoard:
    active: dict[str, Scenario] = field(default_factory=dict)

    def start(self, name: str, params: dict[str, Any], now: datetime) -> Scenario | None:
        if name not in NAMES:
            return None
        params = dict(params)
        rider_id = None
        if name == "puncture":
            rider_id = params.setdefault("rider_id", DEFAULT_PUNCTURE_RIDER)
        scenario = Scenario(name, params, rider_id=rider_id)
        existing = self.active.get(scenario.key)
        if name == "not_home":
            scenario.drops_left = int(params.get("count", NOT_HOME_DROPS))
        else:
            scenario.ends_at = now + DURATIONS[name]
        if existing is not None:
            existing.ends_at = scenario.ends_at
            existing.drops_left = scenario.drops_left
            return None
        self.active[scenario.key] = scenario
        return scenario

    def expire(self, now: datetime) -> list[Scenario]:
        done = [s for s in self.active.values() if s.ends_at is not None and now >= s.ends_at]
        for scenario in done:
            del self.active[scenario.key]
        return done

    def consume_not_home(self) -> tuple[bool, Scenario | None]:
        scenario = self.active.get("not_home")
        if scenario is None:
            return False, None
        scenario.drops_left -= 1
        if scenario.drops_left > 0:
            return True, None
        del self.active["not_home"]
        return True, scenario

    def is_active(self, name: str) -> bool:
        return name in self.active

    def punctured(self, rider_id: str) -> bool:
        return f"puncture:{rider_id}" in self.active
