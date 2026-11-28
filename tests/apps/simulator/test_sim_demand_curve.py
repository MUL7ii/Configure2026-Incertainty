import random

import pytest

from simcore.demand import OFF_PEAK_PER_HOUR, PEAK_PER_HOUR, arrivals_this_second, rate_per_hour


@pytest.mark.parametrize("hour", [12.0, 13.0, 13.99, 19.0, 20.5, 21.5])
def test_meal_peaks_run_at_peak_rate(hour):
    assert rate_per_hour(hour) == PEAK_PER_HOUR == 60


@pytest.mark.parametrize("hour", [3.0, 9.0, 11.0, 15.5, 17.0, 23.0])
def test_off_peak_runs_at_base_rate(hour):
    assert rate_per_hour(hour) == OFF_PEAK_PER_HOUR == 15


def test_rate_ramps_up_into_lunch():
    assert 15 < rate_per_hour(11.75) < 60
    assert rate_per_hour(11.6) < rate_per_hour(11.9)


def _simulated_hour_count(rate: float, seed: int = 3) -> int:
    rng = random.Random(seed)
    return sum(arrivals_this_second(rng, rate) for _ in range(3600))


def test_poisson_arrivals_match_rate_over_an_hour():
    assert 45 <= _simulated_hour_count(60) <= 75
    assert 6 <= _simulated_hour_count(15) <= 26


def test_arrivals_are_repeatable_for_a_seed():
    assert _simulated_hour_count(60, seed=9) == _simulated_hour_count(60, seed=9)
