import pytest

from clm_shared.fleet import BIKE, CARGO_3W, EV_SCOOTER, VEHICLES, can_carry, default_fleet


def test_vehicle_capacities():
    assert (BIKE.cap_kg, BIKE.cap_l) == (12, 40)
    assert (EV_SCOOTER.cap_kg, EV_SCOOTER.cap_l) == (15, 50)
    assert (CARGO_3W.cap_kg, CARGO_3W.cap_l) == (300, 800)


def test_vehicle_registry_keys_match_contract_names():
    assert set(VEHICLES) == {"bike", "ev_scooter", "cargo_3w"}
    assert all(v.name == k for k, v in VEHICLES.items())


def test_default_fleet_layout():
    fleet = default_fleet()
    assert [r.rider_id for r in fleet] == [f"R{i}" for i in range(1, 16)]
    kinds = [r.vehicle.name for r in fleet]
    assert kinds[:10] == ["bike"] * 10
    assert kinds[10:13] == ["ev_scooter"] * 3
    assert kinds[13:] == ["cargo_3w"] * 2


def test_battery_only_on_ev_scooter():
    assert EV_SCOOTER.has_battery
    assert not BIKE.has_battery and not CARGO_3W.has_battery


@pytest.mark.parametrize(
    ("vehicle", "bulk", "expected"),
    [
        (BIKE, False, True),
        (EV_SCOOTER, False, True),
        (CARGO_3W, False, True),
        (BIKE, True, False),
        (EV_SCOOTER, True, False),
        (CARGO_3W, True, True),
    ],
)
def test_can_carry_bulk_only_on_cargo(vehicle, bulk, expected):
    assert can_carry(vehicle, bulk) is expected
