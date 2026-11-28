from datetime import datetime, time, timedelta

from sim_helpers import make_order

from clm_shared.envelope import IST

LATE = datetime(2026, 11, 29, 22, 59, 50, tzinfo=IST)
HOURS = {"open_at": time(11, 30), "close_at": time(23, 0)}


def _run(world, seconds):
    events = []
    for _ in range(seconds):
        events.extend(world.step())
    return events


def test_no_new_orders_while_closed(make_world):
    world = make_world(start=datetime(2026, 11, 29, 23, 5, tzinfo=IST), **HOURS)
    world.add_order(make_order(world.net, "O1", now=world.clock.now))
    events = _run(world, 1800)
    placed = [e for e in events if e.type == "order.placed"]
    assert placed[0].order_id == "O1"
    assert all(world.is_open_at(e.sim_ts) for e in placed[1:])


def test_store_reopens_next_morning_once_everything_is_delivered(make_world):
    world = make_world(start=LATE, demand=False, **HOURS)
    _run(world, 20)
    opening = datetime(2026, 11, 30, 11, 30, tzinfo=IST)
    assert opening < world.clock.now < opening + timedelta(seconds=20)
    assert world.is_open()


def test_store_waits_for_open_orders_before_skipping_the_night(make_world, net):
    world = make_world(start=LATE, demand=False, **HOURS)
    world.add_order(make_order(net, "O1", now=LATE))
    _run(world, 30)
    assert world.clock.now.date() == LATE.date()
    assert not world.is_open()


def test_store_hours_are_off_by_default(make_world):
    world = make_world(start=LATE, demand=False)
    _run(world, 20)
    assert world.clock.now == LATE + timedelta(seconds=20)
    assert world.is_open()
