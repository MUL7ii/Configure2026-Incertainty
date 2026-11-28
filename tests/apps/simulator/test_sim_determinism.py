from datetime import UTC, datetime

from sim_helpers import START, run

from clm_shared.envelope import IST

FROZEN_WALL = datetime(2026, 11, 29, 6, 0, tzinfo=UTC)


def _stream(make_world, seed, start=START, seconds=200):
    world = make_world(seed=seed, start=start, wall_now=lambda: FROZEN_WALL)
    return [e.to_dict() for e in run(world, seconds)]


def test_same_seed_gives_identical_first_200_events(make_world):
    assert _stream(make_world, 11)[:200] == _stream(make_world, 11)[:200]


def test_same_seed_gives_identical_busy_half_hour(make_world):
    noon = datetime(2026, 11, 29, 12, 30, tzinfo=IST)
    first = _stream(make_world, 5, noon, 1800)
    assert first == _stream(make_world, 5, noon, 1800)
    assert any(e["type"] == "order.delivered" for e in first)


def test_different_seeds_diverge(make_world):
    noon = datetime(2026, 11, 29, 12, 30, tzinfo=IST)
    assert _stream(make_world, 1, noon, 600) != _stream(make_world, 2, noon, 600)


def _orders(make_world, seed, mode, seconds=1800):
    noon = datetime(2026, 11, 29, 12, 30, tzinfo=IST)
    world = make_world(seed=seed, start=noon, wall_now=lambda: FROZEN_WALL)
    world.mode = mode
    placed = [e.to_dict() for e in run(world, seconds) if e.type == "order.placed"]
    return [(e["order_id"], e["sim_ts"], e["data"]) for e in placed]


def test_same_seed_places_the_same_orders_whatever_the_dispatch_mode(make_world):
    naive = _orders(make_world, 7, "suggest")
    assert naive and naive == _orders(make_world, 7, "auto")
