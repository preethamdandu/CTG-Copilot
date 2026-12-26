"""Synthetic traces with a known number of accelerations and decelerations."""

import numpy as np
import pytest

from ctg.features import (
    baseline_fhr,
    compute_features,
    count_accelerations,
    deceleration_counts,
    short_term_variability_ms,
)

FS = 4.0
BASELINE = 140.0


def _seconds(second: float) -> int:
    return int(round(second * FS))


def _paint_deceleration(
    fhr: np.ndarray,
    start_s: float,
    nadir_s: float,
    end_s: float,
    depth: float = 40.0,
) -> None:
    start, nadir, end = _seconds(start_s), _seconds(nadir_s), _seconds(end_s)
    fhr[start:nadir] = np.linspace(BASELINE - 15, BASELINE - depth, nadir - start, endpoint=False)
    fhr[nadir:end] = np.linspace(BASELINE - depth, BASELINE - 15, end - nadir, endpoint=False)
    fhr[nadir] = BASELINE - depth


def _add_contraction(uc: np.ndarray, peak_s: float, width_s: float = 45.0, height: float = 100.0) -> None:
    peak = _seconds(peak_s)
    half = _seconds(width_s / 2)
    uc[peak - half : peak + half] = height
    uc[peak] = height + 10


def test_baseline_ignores_excursions_beyond_15_bpm() -> None:
    fhr = np.full(2400, BASELINE)
    fhr[100:200] = 180.0
    fhr[400:500] = 90.0
    assert baseline_fhr(fhr) == pytest.approx(BASELINE, abs=0.05)


def test_entropy_is_zero_on_a_flat_trace_and_higher_when_the_rate_varies() -> None:
    from ctg.features import shannon_entropy_bpm

    flat = np.full(2400, BASELINE)
    varied = np.tile(np.array([130.0, 140.0, 150.0, 160.0]), 600)
    assert shannon_entropy_bpm(flat) == pytest.approx(0.0)
    assert shannon_entropy_bpm(varied) > 1.0


def test_model_features_average_available_windows_and_include_entropy() -> None:
    from ctg.features import compute_model_features

    fhr = np.full(2400 * 3, BASELINE)
    model = compute_model_features(fhr, uc=np.zeros_like(fhr), fs=FS)
    assert model["baseline_bpm"] == pytest.approx(BASELINE, abs=0.5)
    assert model["entropy_bits"] == pytest.approx(0.0)
    assert "delivery_type" not in model


def test_flat_trace_has_near_zero_variability() -> None:
    from ctg.features import variability_bpm

    assert variability_bpm(np.full(2400, BASELINE), FS, baseline=BASELINE) == pytest.approx(0.0)


def test_variability_ignores_a_deceleration() -> None:
    from ctg.features import variability_bpm

    fhr = np.full(2400, BASELINE)
    # A deep deceleration must not become the variability amplitude.
    fhr[400:700] = 90.0
    assert variability_bpm(fhr, FS, baseline=BASELINE) == pytest.approx(0.0)


def test_stv_rmssd_on_a_flat_trace_is_zero() -> None:
    assert short_term_variability_ms(np.full(200, 140.0)) == 0.0


def test_stv_does_not_difference_across_a_gap() -> None:
    fhr = np.array([140.0, 140.0, np.nan, 140.0, 150.0])
    # Only the (140, 140) pair and the (140, 150) pair are neighbors.
    rr_140 = 60_000.0 / 140.0
    rr_150 = 60_000.0 / 150.0
    expected = np.sqrt(np.mean(np.square([0.0, rr_150 - rr_140])))
    assert short_term_variability_ms(fhr) == pytest.approx(expected)


def test_two_accelerations_are_counted_and_a_short_bump_is_not() -> None:
    fhr = np.full(2400, BASELINE)
    # 20 s at +30 bpm, twice. A 10 s bump is under the 15 s rule.
    fhr[_seconds(30) : _seconds(50)] = 170.0
    fhr[_seconds(80) : _seconds(100)] = 165.0
    fhr[_seconds(120) : _seconds(130)] = 170.0
    assert count_accelerations(fhr, FS, BASELINE) == 2
    features = compute_features(fhr, uc=np.zeros_like(fhr), fs=FS)
    assert features.n_accelerations == 2
    assert features.baseline_bpm == pytest.approx(BASELINE, abs=0.5)
    assert features.figo_category in {"normal", "suspicious", "pathological"}
    assert "ph" not in features.as_dict()
    assert "delivery_type" not in features.as_dict()


def test_one_of_each_deceleration_type() -> None:
    n = _seconds(600)
    fhr = np.full(n, BASELINE)
    uc = np.zeros(n)
    # Early: gradual (35 s to the nadir), nadir on the contraction peak.
    _add_contraction(uc, peak_s=80)
    _paint_deceleration(fhr, start_s=45, nadir_s=80, end_s=100)
    # Late: gradual, nadir 30 s after the contraction peak.
    _add_contraction(uc, peak_s=200)
    _paint_deceleration(fhr, start_s=195, nadir_s=230, end_s=255)
    # Variable: nadir 5 s after onset, so the fall is abrupt.
    _add_contraction(uc, peak_s=340)
    _paint_deceleration(fhr, start_s=300, nadir_s=305, end_s=345)
    # Prolonged: 130 s, which is at least 2 min and under 10 min.
    # The four events together stay under half the window so the median
    # baseline remains 140 bpm.
    _add_contraction(uc, peak_s=500)
    _paint_deceleration(fhr, start_s=430, nadir_s=500, end_s=560)

    assert baseline_fhr(fhr) == pytest.approx(BASELINE, abs=0.5)
    counts = deceleration_counts(fhr, uc, FS, baseline_fhr(fhr))
    assert [counts["early"], counts["late"], counts["variable"], counts["prolonged"]] == [1, 1, 1, 1]

    features = compute_features(fhr, uc, FS)
    assert [features.n_early, features.n_late, features.n_variable, features.n_prolonged] == [1, 1, 1, 1]


def test_flat_uc_stretch_is_unusable_and_short_rest_is_not() -> None:
    from ctg.features import usable_uc_mask

    fs = FS
    uc = np.full(_seconds(600), 20.0)
    # 6 minutes of flat dropout, then a varying usable stretch.
    uc[_seconds(360) :] = 20.0 + 15.0 * np.sin(np.linspace(0, 12, _seconds(240)))
    mask = usable_uc_mask(uc, fs, flat_seconds=300, flat_range=5)
    assert not mask[: _seconds(300)].any()
    assert mask[_seconds(400) :].any()
    short_rest = np.full(_seconds(120), 20.0)
    short_rest[40:80] = 40.0
    assert usable_uc_mask(short_rest, fs, flat_seconds=300, flat_range=5).all()


def test_missing_uc_mask_is_empty() -> None:
    from ctg.features import usable_uc_mask

    assert usable_uc_mask(None, FS).size == 0


def test_gradual_deceleration_without_contractions_is_not_called_early_or_late() -> None:
    fhr = np.full(_seconds(600), BASELINE)
    _paint_deceleration(fhr, start_s=40, nadir_s=80, end_s=110)
    counts = deceleration_counts(fhr, uc=np.zeros_like(fhr), fs=FS, baseline=BASELINE)
    assert counts["early"] == 0
    assert counts["late"] == 0
    assert counts["variable"] == 1
