import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SIM_DIR = ROOT / "apps" / "simulator"
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from sim_helpers import START  # noqa: E402

from clm_shared.roads import RoadNetwork  # noqa: E402


@pytest.fixture(scope="session")
def net() -> RoadNetwork:
    return RoadNetwork.load(ROOT / "data" / "tnagar_drive.json.gz")


@pytest.fixture
def make_world(net):
    def build(seed: int = 1, start: datetime = START, **kwargs):
        from simcore.world import World

        return World(net, seed=seed, start=start, **kwargs)

    return build
