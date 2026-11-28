from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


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
