from datetime import datetime

from clm_shared.envelope import IST, Event, make_event

START = datetime(2026, 11, 29, 11, 30, tzinfo=IST)


class FakeSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, topic: str, event: Event) -> None:
        self.events.append(event)


def command(type_: str, ts: datetime = START, **data) -> Event:
    return make_event(type_, ts, data=data)


def make_order(net, order_id, locality="West Mambalam", kg=3.0, litres=10.0, bulk=False, now=START):
    from datetime import timedelta

    from simcore.model import Order

    from clm_shared.places import locality_by_name

    loc = locality_by_name(locality)
    node = net.nearest_node(loc.lat, loc.lon)
    lat, lon = net.latlon(node)
    return Order(
        order_id=order_id,
        placed_at=now,
        promise_at=now + timedelta(minutes=30),
        locality=locality,
        drop_node=node,
        drop_lat=lat,
        drop_lon=lon,
        weight_kg=kg,
        volume_l=litres,
        bulk=bulk,
    )


def run(world, seconds):
    events = []
    for _ in range(seconds):
        events.extend(world.step())
    return events


def of_type(events, type_):
    return [e for e in events if e.type == type_]
