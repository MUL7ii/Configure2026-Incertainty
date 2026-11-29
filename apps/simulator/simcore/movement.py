from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Final

from clm_shared.geo import LatLon, bearing_deg, haversine_m
from clm_shared.roads import Edge, Route

SPEED_NOISE: Final = 0.15


@dataclass(frozen=True)
class PathLeg:
    len_m: float
    road_class: str
    edge: Edge | None
    noise: float


@dataclass
class Path:
    coords: list[LatLon]
    legs: list[PathLeg]
    idx: int = 0
    off_m: float = 0.0
    heading: float = field(default=0.0)

    @classmethod
    def from_route(cls, route: Route, rng: random.Random) -> Path:
        edges = zip(route.nodes, route.nodes[1:], strict=False)
        coords, legs = list(route.coords[:1]), []
        for leg, edge, end in zip(route.legs, edges, route.coords[1:], strict=True):
            noise = 1.0 + rng.uniform(-SPEED_NOISE, SPEED_NOISE)
            points = [coords[-1], *leg.shape, end]
            spans = [haversine_m(*a, *b) for a, b in pairwise(points)]
            total = sum(spans)
            for point, span in zip(points[1:], spans, strict=True):
                share = span / total if total else 1.0 / len(spans)
                legs.append(PathLeg(leg.len_m * share, leg.road_class, edge, noise))
                coords.append(point)
        return cls(coords, legs)

    @property
    def done(self) -> bool:
        return self.idx >= len(self.legs)

    @property
    def current_leg(self) -> PathLeg | None:
        return None if self.done else self.legs[self.idx]

    def position(self) -> LatLon:
        if self.done:
            return self.coords[-1]
        a, b = self.coords[self.idx], self.coords[self.idx + 1]
        t = self.off_m / self.legs[self.idx].len_m if self.legs[self.idx].len_m else 1.0
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    def advance(self, dt_s: float, kmh_for: Callable[[PathLeg], float]) -> float:
        budget, moved = dt_s, 0.0
        while budget > 1e-9 and not self.done:
            leg = self.legs[self.idx]
            mps = max(kmh_for(leg), 0.1) / 3.6
            left = leg.len_m - self.off_m
            if left / mps <= budget:
                moved += left
                budget -= left / mps
                self._heading_of(self.idx)
                self.idx += 1
                self.off_m = 0.0
            else:
                moved += mps * budget
                self.off_m += mps * budget
                budget = 0.0
        if not self.done:
            self._heading_of(self.idx)
        return moved

    def _heading_of(self, idx: int) -> None:
        a, b = self.coords[idx], self.coords[idx + 1]
        if a != b:
            self.heading = bearing_deg(*a, *b)

    def rest_of_edge(self, here: LatLon) -> Path:
        leg = self.legs[self.idx]
        end = self.idx + 1
        while end < len(self.legs) and self.legs[end].edge == leg.edge:
            end += 1
        head = replace(leg, len_m=leg.len_m - self.off_m)
        return Path(
            [here, *self.coords[self.idx + 1 : end + 1]], [head, *self.legs[self.idx + 1 : end]]
        )

    def then(self, other: Path) -> Path:
        return Path([*self.coords, *other.coords[1:]], [*self.legs, *other.legs])
