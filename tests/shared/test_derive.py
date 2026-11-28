from support import at, ev

from clm_shared.derive import derive


def test_derive_inherits_time_and_hub_from_source():
    src = ev("rider.position", 42, "R1", lat=1.0)
    out = derive(src, "rider.state", rider_id="R1", data={"state": "idle"})
    assert out.type == "rider.state"
    assert out.sim_ts == at(42)
    assert out.wall_ts == src.wall_ts
    assert out.hub_id == src.hub_id
    assert out.rider_id == "R1"
    assert out.order_id is None
    assert out.data == {"state": "idle"}
