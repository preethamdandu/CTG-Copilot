"""The candidate readings, on invented heart rates in which the baseline and the events are known."""

import numpy as np
import pytest

from scripts import new_reading as new

FS, SECONDS = 4, 3600
T = np.arange(SECONDS * FS) / FS


def _rate(line: np.ndarray | float = 140.0, bumps: tuple[tuple[int, int, float], ...] = (), noise: float = 2.0) -> np.ndarray:
    rate = np.zeros(T.size) + line
    for start, end, bpm in bumps:
        inside = (T >= start) & (T < end)
        rate[inside] += bpm * np.sin(np.pi * (T[inside] - start) / (end - start))
    return rate + np.random.default_rng(3).normal(0, noise, T.size)


def _line(rate: np.ndarray, **more: float) -> np.ndarray:
    grid = new.median_line(new.measure.per_second(rate, FS), **{"window": 600, "steady": 15, "trim": 12} | more)
    return np.interp(T, np.arange(grid.size) * 10, grid)


def test_the_line_stays_on_the_baseline_through_falls_and_rises() -> None:
    line = _line(_rate(bumps=((600, 720, -40), (900, 1080, -35), (2000, 2040, 30), (2600, 2860, -45))))
    assert np.abs(line - 140).max() < 4


def test_the_line_follows_a_slow_change() -> None:
    true = 140 + 12 * np.sin(2 * np.pi * T / 3600)
    assert np.abs(_line(_rate(true)) - true)[600 * FS : -600 * FS].max() < 4


def test_missing_signal_and_very_little_signal_give_a_line() -> None:
    rate = _rate()
    rate[1000 * FS : 2400 * FS] = np.nan
    assert np.abs(_line(rate) - 140).max() < 3
    rate[100:] = np.nan
    assert np.isfinite(_line(rate)).all()
    with pytest.raises(ValueError, match="no finite"):
        _line(np.full(T.size, np.nan))


def test_an_acceleration_with_a_short_dip_is_one_and_its_length_is_whole() -> None:
    rate = _rate(noise=0.0, bumps=((1000, 1040, 25),))
    rate[1018 * FS : 1020 * FS] -= 14  # ends it under the present rule
    line = np.full(T.size, 140.0)
    assert new.measure.find_accelerations(rate, line, FS) == []
    (start, end), = new.find_rises(rate, line, FS, back=5, high=5, join=15)
    assert start == pytest.approx(1002, abs=3) and end == pytest.approx(1038, abs=3)


def test_what_is_no_acceleration() -> None:
    line = np.full(T.size, 140.0)
    for bumps in (((1000, 1040, 12),), ((1000, 1008, 30),), ((1000, 1700, 40),)):  # too low, too short, 10 minutes or more
        assert new.find_rises(_rate(noise=0.0, bumps=bumps), line, FS, back=5, high=0, join=15) == []
    assert new.find_rises(_rate(noise=0.0, bumps=((1000, 1030, 15.5),)), line, FS, back=5, high=10, join=15) == []


def test_the_rules_for_falls_with_the_present_settings_are_the_present_rules() -> None:
    rate = _rate(bumps=((600, 700, -40), (740, 860, -30), (2000, 2300, -30), (2700, 2720, -30)))
    line = np.full(T.size, 140.0)
    assert new.find_falls(rate, line, FS, join=60, back_seconds=15, low=0) == new.measure.find_falls(rate, line, FS)


def test_settings_for_falls_separate_and_drop() -> None:
    line = np.full(T.size, 140.0)
    two = _rate(noise=0.0, bumps=((600, 700, -60), (702, 802, -60)))
    assert len(new.find_falls(two, line, FS, join=60, back_seconds=15, low=0)) == 1
    assert len(new.find_falls(two, line, FS, join=60, back_seconds=5, low=0)) == 2
    small = _rate(noise=0.0, bumps=((600, 640, -15.5),))
    assert len(new.find_falls(small, line, FS, join=60, back_seconds=15, low=0)) == 1
    assert new.find_falls(small, line, FS, join=60, back_seconds=15, low=10) == []


def test_the_trained_weight_learns_where_the_baseline_is() -> None:
    falls = ((600, 720, -40), (1200, 1320, -35), (2400, 2580, -30))
    rate = new.measure.per_second(_rate(bumps=falls), FS)
    seconds = np.arange(rate.size)
    baseline = 1.0 - np.any([(seconds >= a) & (seconds < b) for a, b, _bpm in falls], axis=0)
    chance = new.train(new.features(rate), baseline).chance(new.features(rate))
    assert chance[baseline == 1].mean() > 0.9 and chance[baseline == 0].mean() < 0.3
    line = new.median_line(rate, 600, trim=12, weight=np.maximum(chance, 0.02))
    assert np.abs(line - 140).max() < 4
