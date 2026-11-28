from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from .roads import RoadNetwork

GRAPH_FILE = "tnagar_drive.json.gz"


def load_default_network(env: Mapping[str, str] = os.environ) -> RoadNetwork:
    here = Path(__file__).resolve()
    candidates = [Path(env["GRAPH_PATH"])] if env.get("GRAPH_PATH") else []
    candidates += [here.parents[1] / "data" / GRAPH_FILE, here.parents[2] / "data" / GRAPH_FILE]
    for path in candidates:
        if path.exists():
            return RoadNetwork.load(path)
    raise FileNotFoundError(f"road graph not found in {[str(p) for p in candidates]}")
