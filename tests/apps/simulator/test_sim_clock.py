from datetime import timedelta

from sim_helpers import START
from simcore.clock import SimClock


def test_tick_advances_one_simulated_second():
    clock = SimClock(START, speed=5)
    clock.tick()
    clock.tick()
    assert clock.now == START + timedelta(seconds=2)


def test_wall_sleep_is_inverse_of_speed_and_follows_speed_changes():
    clock = SimClock(START, speed=5)
    assert clock.wall_sleep_s == 0.2
    clock.set_speed(10)
    assert clock.wall_sleep_s == 0.1


def test_nonpositive_speed_is_rejected():
    clock = SimClock(START, speed=5)
    clock.set_speed(0)
    assert clock.speed == 5
