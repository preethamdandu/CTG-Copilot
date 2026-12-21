"""Interpretable features on the last 10 minutes of an FHR trace.

Baseline uses iterative trimming. Short-term variability is the RMSSD of
successive valid samples, converted from bpm to milliseconds. Accelerations
and decelerations use a 15 bpm / 15 s rule. Deceleration type uses the shape
(abrupt vs gradual, and duration) and, for gradual events, the lag between
the nadir and the nearest contraction peak.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from ctg.figo import Category, figo_category
from ctg.preprocess import extract_last_complete_window, fill_short_gaps

ACCEL_DECEL_BPM = 15.0
MIN_EVENT_SECONDS = 15.0
ABRUPT_SECONDS = 30.0
PROLONGED_SECONDS = 120.0
BASELINE_CHANGE_SECONDS = 600.0
NADIR_ALIGN_SECONDS = 15.0
TRIM_BPM = 15.0


@dataclass(frozen=True)
class FeatureSet:
    """Features for one analysis window. No outcome fields (pH, Apgar, base deficit)."""

    baseline_bpm: float
    stv_ms: float
    variability_bpm: float
    n_accelerations: int
    n_early: int
    n_late: int
    n_variable: int
    n_prolonged: int
    invalid_fraction: float
    figo_category: Category

    def as_dict(self) -> dict[str, object]:
        """Return the features as a plain dictionary."""
        return asdict(self)


def _finite(signal: np.ndarray) -> np.ndarray:
    values = np.asarray(signal, dtype=float)
    return values[np.isfinite(values)]


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Return ``[start, end)`` index pairs for contiguous True runs."""
    runs: list[tuple[int, int]] = []
    index = 0
    n_samples = mask.size
    while index < n_samples:
        if not mask[index]:
            index += 1
            continue
        end = index + 1
        while end < n_samples and mask[end]:
            end += 1
        runs.append((index, end))
        index = end
    return runs


def baseline_fhr(
    fhr: np.ndarray,
    trim_bpm: float = TRIM_BPM,
    max_iter: int = 20,
) -> float:
    """Estimate baseline heart rate by iterative trimming.

    Start from the median of finite samples. Each pass drops samples farther
    than ``trim_bpm`` from the current estimate and replaces the estimate
    with the mean of what remains. Stop when the estimate moves by less than
    0.05 bpm. The default band is 15 bpm, the same amplitude used to mark
    accelerations and decelerations, so those excursions are left out of the
    baseline.

    Raises
    ------
    ValueError
        If there are no finite samples.
    """
    values = _finite(fhr)
    if values.size == 0:
        raise ValueError("no finite FHR samples for baseline")
    baseline = float(np.median(values))
    for _ in range(max_iter):
        keep = np.abs(values - baseline) <= trim_bpm
        if int(keep.sum()) < max(5, int(0.05 * values.size)):
            break
        updated = float(np.mean(values[keep]))
        if abs(updated - baseline) < 0.05:
            return updated
        baseline = updated
        values = values[keep]
    return baseline


def short_term_variability_ms(fhr: np.ndarray) -> float:
    """RMSSD of successive valid FHR samples, in milliseconds.

    Each finite positive sample is converted with ``RR = 60000 / bpm``.
    A difference is taken only when two neighboring samples are both valid,
    so a gap does not become a false beat-to-beat jump. CTU-UHB is sampled
    at 4 Hz, so this is the interval difference of the stored samples, not
    a raw QRS tachogram.

    Returns NaN when fewer than two neighboring valid samples exist.
    """
    values = np.asarray(fhr, dtype=float)
    valid = np.isfinite(values) & (values > 0)
    if int(valid.sum()) < 2:
        return float("nan")
    intervals = np.full(values.shape, np.nan)
    intervals[valid] = 60_000.0 / values[valid]
    paired = valid[1:] & valid[:-1]
    if not np.any(paired):
        return float("nan")
    diff = intervals[1:][paired] - intervals[:-1][paired]
    return float(np.sqrt(np.mean(diff**2)))


def variability_bpm(
    fhr: np.ndarray,
    fs: float,
    baseline: float | None = None,
    band_bpm: float = 20.0,
) -> float:
    """Median one-minute oscillation amplitude around the baseline, in bpm.

    For each minute, samples farther than ``band_bpm`` from the baseline are
    left out so accelerations and decelerations do not become the amplitude.
    The minute amplitude is the 90th percentile minus the 10th percentile of
    the remaining samples. Minutes with too few in-band samples are skipped.
    The returned value is the median of those minute amplitudes.

    This is the amplitude the Category I/II/III reference compares with the
    5–25 bpm band. It is not the same quantity as :func:`short_term_variability_ms`.
    """
    if fs <= 0:
        raise ValueError(f"fs must be positive, got {fs}")
    values = np.asarray(fhr, dtype=float)
    if baseline is None:
        baseline = baseline_fhr(values)
    minute = max(1, int(round(fs * 60.0)))
    amplitudes: list[float] = []
    for start in range(0, values.size - minute + 1, minute):
        segment = values[start : start + minute]
        segment = segment[np.isfinite(segment) & (np.abs(segment - baseline) <= band_bpm)]
        if segment.size < minute * 0.4:
            continue
        amplitudes.append(float(np.percentile(segment, 90) - np.percentile(segment, 10)))
    if amplitudes:
        return float(np.median(amplitudes))
    in_band = values[np.isfinite(values) & (np.abs(values - baseline) <= band_bpm)]
    if in_band.size == 0:
        return float("nan")
    return float(np.percentile(in_band, 90) - np.percentile(in_band, 10))


def count_accelerations(
    fhr: np.ndarray,
    fs: float,
    baseline: float,
    amplitude_bpm: float = ACCEL_DECEL_BPM,
    min_seconds: float = MIN_EVENT_SECONDS,
) -> int:
    """Count accelerations: rises of ``amplitude_bpm`` lasting at least ``min_seconds``.

    A missing sample splits a run. The run length is ``n_samples / fs``.
    """
    values = np.asarray(fhr, dtype=float)
    above = np.isfinite(values) & (values >= baseline + amplitude_bpm)
    return _count_long_enough(above, fs, min_seconds)


def detect_contractions(
    uc: np.ndarray,
    fs: float,
    min_seconds: float = 30.0,
) -> list[tuple[int, int, int]]:
    """Detect uterine contractions as ``(start, peak, end)`` sample indices.

    Resting tone is the 10th percentile of finite samples. A contraction is
    a run of at least ``min_seconds`` above that tone by 30% of the distance
    from the tone to the 95th percentile (and by at least 5 units). The peak
    is the maximum inside the run.
    """
    values = np.asarray(uc, dtype=float)
    finite = _finite(values)
    if finite.size == 0 or fs <= 0:
        return []
    rest = float(np.percentile(finite, 10))
    high = float(np.percentile(finite, 95))
    threshold = rest + max(5.0, 0.30 * (high - rest))
    above = np.isfinite(values) & (values >= threshold)
    found: list[tuple[int, int, int]] = []
    min_samples = min_seconds * fs
    for start, end in _runs(above):
        if (end - start) < min_samples:
            continue
        peak = start + int(np.argmax(values[start:end]))
        found.append((start, peak, end))
    return found


def _count_long_enough(mask: np.ndarray, fs: float, min_seconds: float) -> int:
    return sum(1 for start, end in _runs(mask) if (end - start) / fs >= min_seconds)


def _kind_from_timing(
    nadir: int,
    contractions: list[tuple[int, int, int]],
    fs: float,
) -> str:
    """Label a gradual deceleration from its lag behind the contraction peak.

    No contraction to compare against cannot support an early or late label,
    so the event is counted as variable rather than dropped.
    """
    if not contractions:
        return "variable"
    containing = [item for item in contractions if item[0] <= nadir < item[2]]
    if containing:
        peak = containing[0][1]
    else:
        peak = min(contractions, key=lambda item: abs(item[1] - nadir))[1]
    lag_seconds = (nadir - peak) / fs
    if abs(lag_seconds) <= NADIR_ALIGN_SECONDS:
        return "early"
    if lag_seconds > NADIR_ALIGN_SECONDS:
        return "late"
    return "variable"


def deceleration_counts(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    baseline: float,
    amplitude_bpm: float = ACCEL_DECEL_BPM,
    min_seconds: float = MIN_EVENT_SECONDS,
) -> dict[str, int]:
    """Count early, late, variable, and prolonged decelerations.

    A deceleration is a run at least ``min_seconds`` long at least
    ``amplitude_bpm`` below baseline. Runs of 10 minutes or longer are
    treated as a baseline change and are not counted.

    * **prolonged** — duration of at least 2 minutes and under 10 minutes.
    * **variable** — not prolonged, and the fall from onset to nadir is
      under 30 seconds (abrupt), or a gradual fall with no contraction
      peak within 15 seconds after the nadir.
    * **early** — gradual, and the nadir is within 15 seconds of a
      contraction peak.
    * **late** — gradual, and the nadir is more than 15 seconds after a
      contraction peak.

    Parameters
    ----------
    uc:
        Uterine-contraction signal aligned with ``fhr``. ``None`` or a flat
        signal leaves no peaks, so gradual events are counted as variable.
    """
    values = np.asarray(fhr, dtype=float)
    below = np.isfinite(values) & (values <= baseline - amplitude_bpm)
    contractions = [] if uc is None else detect_contractions(uc, fs)
    counts = {"early": 0, "late": 0, "variable": 0, "prolonged": 0}
    for start, end in _runs(below):
        duration = (end - start) / fs
        if duration < min_seconds or duration >= BASELINE_CHANGE_SECONDS:
            continue
        segment = values[start:end]
        nadir = start + int(np.nanargmin(segment))
        onset_to_nadir = (nadir - start) / fs
        if duration >= PROLONGED_SECONDS:
            kind = "prolonged"
        elif onset_to_nadir < ABRUPT_SECONDS:
            kind = "variable"
        else:
            kind = _kind_from_timing(nadir, contractions, fs)
        counts[kind] += 1
    return counts


def compute_features(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    minutes: float = 10.0,
    max_gap_seconds: float = 15.0,
) -> FeatureSet:
    """Preprocess FHR and compute the feature set on the last window.

    ``uc`` is windowed to the same end of the recording but zeros are kept,
    because 0 is a valid contraction-channel resting value. Outcome fields
    are not an input to this function.
    """
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    fhr_window, end = extract_last_complete_window(filled, fs=fs, minutes=minutes)
    start = end - fhr_window.size
    if uc is None:
        uc_window = None
    else:
        uc_values = np.asarray(uc, dtype=float)
        if uc_values.size < end:
            raise ValueError("UC signal is shorter than the FHR analysis window")
        # Same sample range as the FHR window. UC zeros are kept: 0 is a
        # resting contraction value, not a dropout.
        uc_window = uc_values[start:end].copy()
    baseline = baseline_fhr(fhr_window)
    counts = deceleration_counts(fhr_window, uc_window, fs, baseline)
    invalid = float(np.mean(~np.isfinite(fhr_window)))
    variability = variability_bpm(fhr_window, fs, baseline=baseline)
    if not np.isfinite(variability):
        raise ValueError("variability could not be computed on the analysis window")
    category = figo_category(
        baseline_bpm=baseline,
        variability_bpm=variability,
        n_early=counts["early"],
        n_late=counts["late"],
        n_variable=counts["variable"],
        n_prolonged=counts["prolonged"],
    )
    return FeatureSet(
        baseline_bpm=baseline,
        stv_ms=short_term_variability_ms(fhr_window),
        variability_bpm=variability,
        n_accelerations=count_accelerations(fhr_window, fs, baseline),
        n_early=counts["early"],
        n_late=counts["late"],
        n_variable=counts["variable"],
        n_prolonged=counts["prolonged"],
        invalid_fraction=invalid,
        figo_category=category,
    )
