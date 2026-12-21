"""Gap rules and the last 10-minute window, on synthetic signals."""

import numpy as np
import pytest

from ctg.preprocess import (
    SAMPLES_10_MIN_AT_4HZ,
    extract_last_window,
    fill_short_gaps,
    mark_missing,
    preprocess_fhr,
    window_length,
)


def test_zero_and_nonfinite_are_missing() -> None:
    out = mark_missing(np.array([140.0, 0.0, np.nan, np.inf, 150.0]))
    assert np.isnan(out[1])
    assert np.isnan(out[2])
    assert np.isnan(out[3])
    assert out[0] == 140.0
    assert out[4] == 150.0


def test_short_gap_is_linearly_interpolated() -> None:
    # 3 missing samples at 4 Hz is 0.75 s, under 15 s.
    signal = np.array([10.0, 0.0, 0.0, 0.0, 20.0])
    out = fill_short_gaps(signal, fs=4.0, max_gap_seconds=15.0)
    assert out == pytest.approx([10.0, 12.5, 15.0, 17.5, 20.0])


def test_gap_of_fifteen_seconds_stays_invalid() -> None:
    fs = 4.0
    gap = int(15 * fs)  # exactly 15 s, which is not shorter than the limit
    signal = np.concatenate([np.array([100.0]), np.zeros(gap), np.array([140.0])])
    out = fill_short_gaps(signal, fs=fs, max_gap_seconds=15.0)
    assert out[0] == 100.0
    assert out[-1] == 140.0
    assert np.isnan(out[1:-1]).all()


def test_gap_just_under_fifteen_seconds_is_filled() -> None:
    fs = 4.0
    gap = int(15 * fs) - 1
    signal = np.concatenate([np.array([100.0]), np.zeros(gap), np.array([140.0])])
    out = fill_short_gaps(signal, fs=fs, max_gap_seconds=15.0)
    assert np.isfinite(out).all()
    assert out[0] == 100.0
    assert out[-1] == 140.0


def test_gap_touching_the_edge_is_not_interpolated() -> None:
    signal = np.array([0.0, 0.0, 140.0, 140.0])
    out = fill_short_gaps(signal, fs=4.0, max_gap_seconds=15.0)
    assert np.isnan(out[0]) and np.isnan(out[1])
    assert out[2] == 140.0


def test_gap_duration_uses_the_sampling_rate() -> None:
    # 100 samples at 10 Hz is 10 s (filled). 200 samples is 20 s (invalid).
    short = np.concatenate([np.array([80.0]), np.zeros(100), np.array([100.0])])
    long = np.concatenate([np.array([80.0]), np.zeros(200), np.array([100.0])])
    assert np.isfinite(fill_short_gaps(short, fs=10.0)).all()
    assert np.isnan(fill_short_gaps(long, fs=10.0)[1:-1]).all()


def test_last_window_is_2400_samples_at_4_hz() -> None:
    assert window_length(4.0, 10.0) == SAMPLES_10_MIN_AT_4HZ == 2400
    signal = np.arange(2500, dtype=float)
    window = extract_last_window(signal, fs=4.0, minutes=10.0)
    assert window.shape == (2400,)
    assert window[0] == 100.0
    assert window[-1] == 2499.0


def test_short_signal_raises() -> None:
    with pytest.raises(ValueError, match="need 2400"):
        extract_last_window(np.ones(100), fs=4.0, minutes=10.0)


def test_preprocess_fills_a_short_dropout_inside_the_window() -> None:
    signal = np.full(2500, 140.0)
    signal[-10] = 0.0
    window = preprocess_fhr(signal, fs=4.0)
    assert window.shape == (2400,)
    assert np.isfinite(window).all()
    assert window.min() == pytest.approx(140.0)


def test_trailing_dropout_is_not_used_as_the_analysis_window() -> None:
    # 10 minutes of valid signal, then 10 minutes of missing FHR.
    signal = np.concatenate([np.full(2400, 140.0), np.zeros(2400)])
    window = preprocess_fhr(signal, fs=4.0)
    assert window.shape == (2400,)
    assert np.isfinite(window).all()
    assert window.mean() == pytest.approx(140.0)
