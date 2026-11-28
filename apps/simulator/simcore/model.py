from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from clm_shared.fleet import RiderSpec

from .movement import Path


class OrderStatus(Enum):
    PLACED = "placed"
    ASSIGNED = "assigned"
    CARRIED = "carried"
    DELIVERED = "delivered"


@dataclass
class Order:
    order_id: str
    placed_at: datetime
    promise_at: datetime
    locality: str
    drop_node: int
    drop_lat: float
    drop_lon: float
    weight_kg: float
    volume_l: float
    bulk: bool
    status: OrderStatus = OrderStatus.PLACED
    rider_id: str | None = None
    attempted: bool = False
    returning: bool = False


class RiderState(Enum):
    IDLE = "idle"
    PREP = "prep"
    RIDING = "riding"
    SERVING = "serving"


@dataclass
class Rescue:
    stuck_id: str
    order_ids: list[str]
    by: str


@dataclass
class Rider:
    spec: RiderSpec
    lat: float
    lon: float
    battery_pct: float | None = None
    heading: float = 0.0
    road_class: str = "residential"
    speed_kmh: float = 0.0
    state: RiderState = RiderState.IDLE
    orders: list[Order] = field(default_factory=list)
    node: int = 0
    path: Path | None = None
    purpose: str = "return"
    target: Order | None = None
    until: datetime | None = None
    failing: bool = False
    goal: int = 0
    rescues: list[Rescue] = field(default_factory=list)
    load_secured: bool = False

    @property
    def rider_id(self) -> str:
        return self.spec.rider_id

    @property
    def overloaded(self) -> bool:
        aboard = [o for o in self.orders if o.status in (OrderStatus.ASSIGNED, OrderStatus.CARRIED)]
        vehicle = self.spec.vehicle
        return (
            sum(o.weight_kg for o in aboard) > vehicle.cap_kg
            or sum(o.volume_l for o in aboard) > vehicle.cap_l
        )
