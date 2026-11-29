"""Build-time only: extract the T. Nagar drive graph from OSM into a slim gzipped JSON.

Run with the tools venv (osmnx, scikit-learn):
    .venv-tools/Scripts/python scripts/extract_graph.py
"""

from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

import osmnx as ox

HUB = (13.0418, 80.2341)
DIST_M = 3500
OVERPASS_URLS = [
    "https://overpass-api.de/api",
    "https://maps.mail.ru/osm/tools/overpass/api",
    "https://overpass.private.coffee/api",
    "https://overpass.kumi.systems/api",
]
ATTEMPTS = 8
OUT_DIR = Path(__file__).resolve().parent.parent / "data"

HIGHWAY_RANK = [
    "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link", "residential", "unclassified", "living_street",
]  # fmt: skip

NOTICE = """Road network data (c) OpenStreetMap contributors, available under the Open Database
License: https://www.openstreetmap.org/copyright

tnagar_drive.json.gz is a Derivative Database of OpenStreetMap data (drivable network within
3.5 km of 13.0418, 80.2341, extracted with osmnx). It is offered under the Open Database License
(ODbL) 1.0: https://opendatacommons.org/licenses/odbl/1-0/
"""


def pick_highway(value: object) -> str:
    tags = value if isinstance(value, list) else [value]
    known = [t for t in tags if t in HIGHWAY_RANK]
    if known:
        return min(known, key=HIGHWAY_RANK.index)
    return str(tags[0])


def interior_shape(graph, u: int, v: int, data: dict) -> list[list[float]]:
    line = data.get("geometry")
    if line is None:
        return []
    points = [[round(y, 6), round(x, 6)] for x, y in line.coords]
    start = graph.nodes[u]
    if (points[0][0] - start["y"]) ** 2 + (points[0][1] - start["x"]) ** 2 > (
        points[-1][0] - start["y"]
    ) ** 2 + (points[-1][1] - start["x"]) ** 2:
        points.reverse()
    return points[1:-1]


def to_slim(graph) -> dict:
    nodes = {str(n): [round(d["y"], 6), round(d["x"], 6)] for n, d in graph.nodes(data=True)}
    edges: dict[tuple[int, int], list] = {}
    for u, v, d in graph.edges(data=True):
        shape = interior_shape(graph, u, v, d)
        row = [u, v, round(float(d["length"]), 1), pick_highway(d["highway"])]
        if (u, v) not in edges or row[2] < edges[(u, v)][2]:
            edges[(u, v)] = [*row, shape] if shape else row
        if d.get("oneway") is False and (v, u) not in edges:
            back = [v, u, row[2], row[3]]
            edges[(v, u)] = [*back, shape[::-1]] if shape else back
    return {"nodes": nodes, "edges": list(edges.values())}


def fetch_graph():
    kwargs = dict(dist=DIST_M, dist_type="network", network_type="drive", simplify=True)
    for attempt in range(ATTEMPTS):
        url = OVERPASS_URLS[attempt % len(OVERPASS_URLS)]
        ox.settings.overpass_url = url
        try:
            return ox.graph_from_point(HUB, **kwargs)
        except Exception as exc:  # noqa: BLE001
            print(f"{url} failed: {str(exc)[:120]}", file=sys.stderr)
            time.sleep(min(60, 5 * 2**attempt))
    raise SystemExit("all Overpass endpoints failed")


def main() -> None:
    ox.settings.requests_timeout = 120
    slim = to_slim(ox.truncate.largest_component(fetch_graph(), strongly=True))
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / "tnagar_drive.json.gz"
    payload = json.dumps(slim, separators=(",", ":")).encode()
    with gzip.GzipFile(out, "wb", mtime=0) as fh:
        fh.write(payload)
    (OUT_DIR / "NOTICE").write_text(NOTICE, encoding="utf-8", newline="\n")
    print(f"{len(slim['nodes'])} nodes, {len(slim['edges'])} edges, {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
