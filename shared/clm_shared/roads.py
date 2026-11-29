from __future__ import annotations

import gzip
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import cos, floor, radians
from pathlib import Path
from typing import Any

import networkx as nx

from .geo import _M_PER_DEG, LatLon, distance_to_polyline_m
from .speed import ROAD_CLASSES, normalize_road_class, speed_kmh

Edge = tuple[int, int]
JamEdges = Mapping[Edge, float]

_CELL_DEG = 0.005


@dataclass(frozen=True)
class Leg:
    len_m: float
    road_class: str
    seconds: float
    shape: tuple[LatLon, ...] = ()


@dataclass(frozen=True)
class Route:
    nodes: list[int]
    coords: list[LatLon]
    legs: list[Leg]

    @property
    def seconds(self) -> float:
        return sum(leg.seconds for leg in self.legs)

    @property
    def distance_m(self) -> float:
        return sum(leg.len_m for leg in self.legs)


class RoadNetwork:
    def __init__(self, graph: nx.DiGraph) -> None:
        if graph.number_of_nodes() == 0:
            raise ValueError("road graph is empty")
        self.graph = graph
        self._grid: dict[tuple[int, int], list[int]] = {}
        for node, data in graph.nodes(data=True):
            self._grid.setdefault(_cell(data["lat"], data["lon"]), []).append(node)
        rows = [c[0] for c in self._grid]
        cols = [c[1] for c in self._grid]
        self._bounds = (min(rows), max(rows), min(cols), max(cols))

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> RoadNetwork:
        graph = nx.DiGraph()
        for node_id, (lat, lon) in raw["nodes"].items():
            graph.add_node(int(node_id), lat=lat, lon=lon)
        for u, v, len_m, highway, *rest in raw["edges"]:
            current = graph.get_edge_data(u, v)
            if current is None or len_m < current["len_m"]:
                shape = tuple((lat, lon) for lat, lon in rest[0]) if rest else ()
                graph.add_edge(
                    u, v, len_m=float(len_m), hw=normalize_road_class(highway), shape=shape
                )
        return cls(graph)

    @classmethod
    def load(cls, path: str | Path) -> RoadNetwork:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def latlon(self, node: int) -> LatLon:
        data = self.graph.nodes[node]
        return (data["lat"], data["lon"])

    def nearest_node(self, lat: float, lon: float) -> int:
        row, col = _cell(lat, lon)
        kx = cos(radians(lat)) * _M_PER_DEG
        cell_m = _CELL_DEG * min(kx, _M_PER_DEG)
        min_r, max_r, min_c, max_c = self._bounds
        max_ring = max(abs(row - min_r), abs(row - max_r), abs(col - min_c), abs(col - max_c))
        best, best_d2 = None, float("inf")
        for ring in range(max_ring + 1):
            for cell in _ring(row, col, ring):
                for node in self._grid.get(cell, ()):
                    nlat, nlon = self.latlon(node)
                    d2 = ((nlat - lat) * _M_PER_DEG) ** 2 + ((nlon - lon) * kx) ** 2
                    if d2 < best_d2:
                        best, best_d2 = node, d2
            if best is not None and best_d2 <= (ring * cell_m) ** 2:
                break
        assert best is not None
        return best

    def route(
        self,
        source: int,
        target: int,
        hour: int,
        rain: bool = False,
        jam_edges: JamEdges | None = None,
    ) -> Route:
        weight = self._weight_fn(hour, rain, jam_edges)
        nodes = nx.dijkstra_path(self.graph, source, target, weight=weight)
        return self._build_route(nodes, weight)

    def travel_times_from(
        self,
        source: int,
        hour: int,
        rain: bool = False,
        jam_edges: JamEdges | None = None,
    ) -> dict[int, float]:
        weight = self._weight_fn(hour, rain, jam_edges)
        return nx.single_source_dijkstra_path_length(self.graph, source, weight=weight)

    def travel_seconds(
        self,
        path: Sequence[int],
        hour: int,
        rain: bool = False,
        jam_edges: JamEdges | None = None,
    ) -> float:
        weight = self._weight_fn(hour, rain, jam_edges)
        return sum(weight(u, v, self.graph[u][v]) for u, v in zip(path, path[1:], strict=False))

    def edges_near_polyline(self, polyline: Sequence[LatLon], buffer_m: float) -> set[Edge]:
        near: set[Edge] = set()
        for u, v in self.graph.edges:
            (lat1, lon1), (lat2, lon2) = self.latlon(u), self.latlon(v)
            mid = ((lat1 + lat2) / 2, (lon1 + lon2) / 2)
            if distance_to_polyline_m(*mid, polyline) <= buffer_m:
                near.add((u, v))
        return near

    def _weight_fn(self, hour: int, rain: bool, jam_edges: JamEdges | None):
        mps = {c: speed_kmh(c, hour, rain=rain) / 3.6 for c in ROAD_CLASSES}
        jam = jam_edges or {}

        def weight(u: int, v: int, data: Mapping[str, Any]) -> float:
            return data["len_m"] / (mps[data["hw"]] * jam.get((u, v), 1.0))

        return weight

    def _build_route(self, nodes: list[int], weight) -> Route:
        legs = []
        for u, v in zip(nodes, nodes[1:], strict=False):
            data = self.graph[u][v]
            legs.append(Leg(data["len_m"], data["hw"], weight(u, v, data), data["shape"]))
        return Route(nodes, [self.latlon(n) for n in nodes], legs)


def _cell(lat: float, lon: float) -> tuple[int, int]:
    return (floor(lat / _CELL_DEG), floor(lon / _CELL_DEG))


def _ring(row: int, col: int, r: int) -> Iterable[tuple[int, int]]:
    if r == 0:
        yield (row, col)
        return
    for d in range(-r, r + 1):
        yield (row - r, col + d)
        yield (row + r, col + d)
    for d in range(-r + 1, r):
        yield (row + d, col - r)
        yield (row + d, col + r)
