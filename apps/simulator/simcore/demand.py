from __future__ import annotations

import math
import random
from typing import Final

OFF_PEAK_PER_HOUR: Final = 15.0
PEAK_PER_HOUR: Final = 60.0
SURGE_MULTIPLIER: Final = 2.5
RAMP_HOURS: Final = 0.5
PEAKS: Final = ((12.0, 14.0), (19.0, 21.5))


def rate_per_hour(hour: float) -> float:
    weight = max(_peak_weight(hour, start, end) for start, end in PEAKS)
    return OFF_PEAK_PER_HOUR + (PEAK_PER_HOUR - OFF_PEAK_PER_HOUR) * weight


def _peak_weight(hour: float, start: float, end: float) -> float:
    if start <= hour <= end:
        return 1.0
    gap = start - hour if hour < start else hour - end
    return max(0.0, 1.0 - gap / RAMP_HOURS)


def arrivals_this_second(rng: random.Random, per_hour: float) -> int:
    limit = math.exp(-per_hour / 3600.0)
    count, product = 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count
