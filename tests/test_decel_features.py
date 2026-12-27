"""Hand-made traces for the definitions in evals/NEW_FEATURES.md."""

from __future__ import annotations

import numpy as np
import pytest

from ctg.decel_features import NEW_FEATURE_NAMES, deceleration_features

FS = 4.0
N = 14400


def _features(fhr: np.ndarray, end: int = N) -> dict[str, float]:
    return deceleration_features(fhr, np.zeros(fhr.size), FS, end)


def test_depth_duration_recovery_and_time_below() -> None:
    fhr = np.full(N, 140.0)
    fhr[8000:8160] = 110.0  # 40 s, 30 bpm deep, second half
    fhr[8160:8200] = 130.0  # 10 s at 10 bpm below: not in the event, not yet recovered
    out = _features(fhr)
    assert out["decel_depth_mean_bpm"] == pytest.approx(30, abs=0.1)
    assert out["decel_duration_mean_seconds"] == pytest.approx(40)
    assert out["decel_recovery_mean_seconds"] == pytest.approx(50)
    assert out["minutes_below_baseline"] == pytest.approx(40 / 60)
    assert out["half_change_minutes_below"] == pytest.approx(40 / 60)
    assert out["decel_variability_bpm"] == pytest.approx(0)


def test_no_deceleration_gives_zero_and_missing_variability() -> None:
    out = _features(np.full(N, 140.0))
    assert set(out) == set(NEW_FEATURE_NAMES)
    assert out["decel_depth_mean_bpm"] == out["decel_duration_mean_seconds"] == 0
    assert out["decel_recovery_mean_seconds"] == out["minutes_below_baseline"] == 0
    assert np.isnan(out["decel_variability_bpm"])


def test_variability_inside_a_deceleration() -> None:
    fhr = np.full(N, 140.0)
    fhr[8000:8240] = 100.0 + 5.0 * np.where(np.arange(240) % 2 == 0, 1, -1)
    assert _features(fhr)["decel_variability_bpm"] == pytest.approx(10, abs=0.5)


def test_half_change_in_baseline() -> None:
    fhr = np.r_[np.full(7200, 130.0), np.full(7200, 145.0)]
    assert _features(fhr)["half_change_baseline_bpm"] == pytest.approx(15)


def test_missing_half_gives_missing_changes() -> None:
    fhr = np.full(N, 140.0)
    fhr[:7200] = 0.0
    out = _features(fhr)
    assert np.isnan(out["half_change_baseline_bpm"])
    assert np.isnan(out["half_change_minutes_below"])


def test_only_the_window_is_used() -> None:
    rng = np.random.default_rng(0)
    fhr = 140 + rng.normal(0, 3, N + 2000)
    fhr[5000:5200] -= 40
    start, end = 1000, 1000 + N
    fhr[start - 10 : start + 10] = 0.0  # gaps across both edges
    fhr[end - 10 : end + 10] = 0.0
    before = _features(fhr, end)
    fhr[: start - 10], fhr[end + 10 :] = 60.0, 200.0
    assert _features(fhr, end) == before


def test_a_deceleration_as_short_as_the_smoothing_window() -> None:
    fhr = np.full(N, 140.0)
    fhr[8000:8060] = 110.0  # exactly 15 s, the shortest event
    assert _features(fhr)["decel_variability_bpm"] == pytest.approx(0)
