from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class Vehicle:
    name: str
    cap_kg: float
    cap_l: float
    has_battery: bool = False


@dataclass(frozen=True)
class RiderSpec:
    rider_id: str
    vehicle: Vehicle


BIKE: Final = Vehicle("bike", 12, 40)
EV_SCOOTER: Final = Vehicle("ev_scooter", 15, 50, has_battery=True)
CARGO_3W: Final = Vehicle("cargo_3w", 300, 800)
VEHICLES: Final = {v.name: v for v in (BIKE, EV_SCOOTER, CARGO_3W)}


def default_fleet() -> list[RiderSpec]:
    layout = [(10, BIKE), (3, EV_SCOOTER), (2, CARGO_3W)]
    fleet: list[RiderSpec] = []
    for count, vehicle in layout:
        for _ in range(count):
            fleet.append(RiderSpec(f"R{len(fleet) + 1}", vehicle))
    return fleet


def can_carry(vehicle: Vehicle, bulk: bool) -> bool:
    return vehicle.name == CARGO_3W.name or not bulk
