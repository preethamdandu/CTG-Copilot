"""The protected baseline: held through a sudden long fall, but it follows a lasting or a slow change."""

import numpy as np

from scripts.held_line import held_line
from viewer import next_reading

HOLD = {"window": 900, "steady": 15, "trim": 18, "sudden": 60, "accept": 900, "near": 5}
T = np.arange(3600, dtype=float)
GRID = np.arange(0, 3600, 10)


def _rate(line: np.ndarray, *lows: tuple[int, int, float]) -> np.ndarray:
    rate = line + 3 * np.sin(2 * np.pi * T / 25) + np.random.default_rng(4).normal(0, 1, T.size)
    for start, end, bpm in lows:
        rate -= bpm * np.clip(np.minimum((T - start) / 30, (end - T) / 30), 0, 1)
    return rate


FLAT = np.full(3600, 140.0)


def test_it_is_held_through_a_sudden_long_fall_where_version_3_sinks() -> None:
    rate = _rate(FLAT, (1500, 2220, 40))
    assert np.abs(held_line(rate, **HOLD) - 140).max() < 4
    assert next_reading.median_line(rate, **next_reading.LINE).min() < 115


def test_it_is_held_at_the_end_and_at_the_start() -> None:
    assert np.abs(held_line(_rate(FLAT, (3000, 5000, 35)), **HOLD) - 140).max() < 4
    assert np.abs(held_line(_rate(FLAT, (-900, 500, 35)), **HOLD) - 140).max() < 4


def test_a_steady_lower_rate_that_lasts_is_a_new_baseline() -> None:
    line = held_line(_rate(FLAT, (1800, 9000, 25)), **HOLD)
    assert np.abs(line[GRID > 2300] - 115).max() < 4 and np.abs(line[GRID < 1300] - 140).max() < 4


def test_a_slow_change_is_followed_down_and_up() -> None:
    for first, last in ((150, 126), (126, 150)):
        true = np.interp(T, [1200, 2100], [first, last])
        assert np.abs(held_line(_rate(true), **HOLD) - true[::10]).max() < 5


def test_it_reads_hours_with_little_signal() -> None:
    rate = np.full(3600, np.nan)
    rate[3000:3100] = 140
    assert np.isfinite(held_line(rate, **HOLD)).all()
    rate = _rate(FLAT, (1500, 2220, 40))
    rate[1700:1900] = np.nan
    assert np.abs(held_line(rate, **HOLD) - 140).max() < 4


def test_version_7_ends_the_hold_at_a_part_return() -> None:
    """Falls of 40 bpm on a level that went down by 18 bpm: the rate never comes back to the old baseline."""
    rate = _rate(FLAT, (1200, 1500, 40))
    rate[T >= 1500] = _rate(FLAT - 18, (1800, 1900, 30), (2100, 2200, 30), (2400, 2500, 30))[T >= 1500]
    late = GRID > 1900
    six, seven = held_line(rate, **HOLD), held_line(rate, **HOLD, part_way=0.5)
    assert np.abs(seven[late] - 122).max() < 6
    assert np.abs(held_line(_rate(FLAT, (1500, 2220, 40)), **HOLD, part_way=0.5) - 140).max() < 4
    assert np.isfinite(six).all()
