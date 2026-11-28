import pytest
from support import ROOT

from clm_shared.roads import RoadNetwork


@pytest.fixture(scope="session")
def road_net() -> RoadNetwork:
    return RoadNetwork.load(ROOT / "data" / "tnagar_drive.json.gz")
