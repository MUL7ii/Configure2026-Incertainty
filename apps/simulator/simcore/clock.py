from __future__ import annotations

from datetime import datetime, timedelta


class SimClock:
    def __init__(self, start: datetime, speed: float = 5.0) -> None:
        self.now = start
        self.speed = speed

    def tick(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now

    def set_speed(self, factor: float) -> None:
        if factor > 0:
            self.speed = factor

    @property
    def wall_sleep_s(self) -> float:
        return 1.0 / self.speed
