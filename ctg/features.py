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

from ctg.config import load_config
from ctg.figo import Category, figo_category, figo_category_reference2
from ctg.preprocess import extract_last_complete_window, fill_short_gaps

ACCEL_DECEL_BPM = 15.0
MIN_EVENT_SECONDS = 15.0
ABRUPT_SECONDS = 30.0
PROLONGED_SECONDS = 120.0
PROLONGED_SECONDS_INPUTS4 = 180.0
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

    This is the amplitude the FIGO 2015 reference compares with the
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


def reference_limits() -> dict[str, float]:
    """Return the reference-2 limits from config.yaml."""
    loaded = load_config().get("reference") or {}
    return {
        "repetitive_share": float(loaded.get("repetitive_share", 0.5)),
        "match_after_contraction_seconds": float(loaded.get("match_after_contraction_seconds", 30)),
        "min_usable_uc_minutes": float(loaded.get("min_usable_uc_minutes", 30)),
        "min_contractions": float(loaded.get("min_contractions", 5)),
        "flat_uc_seconds": float(loaded.get("flat_uc_seconds", 300)),
        "flat_uc_range": float(loaded.get("flat_uc_range", 5)),
    }


def usable_uc_mask(
    uc: np.ndarray | None,
    fs: float,
    flat_seconds: float | None = None,
    flat_range: float | None = None,
) -> np.ndarray:
    """Mark usable UC samples.

    A sample is unusable when it is missing, non-finite, or inside a flat
    stretch lasting at least ``flat_seconds`` whose range is below
    ``flat_range``. Short rest between contractions is left usable.
    """
    limits = reference_limits()
    if flat_seconds is None:
        flat_seconds = limits["flat_uc_seconds"]
    if flat_range is None:
        flat_range = limits["flat_uc_range"]
    if uc is None:
        return np.zeros(0, dtype=bool)
    values = np.asarray(uc, dtype=float)
    usable = np.isfinite(values)
    if values.size == 0 or fs <= 0:
        return usable
    block = max(1, int(round(30.0 * fs)))
    block_flat: list[bool] = []
    for start in range(0, values.size, block):
        sample = values[start : start + block]
        finite = sample[np.isfinite(sample)]
        block_flat.append(finite.size == 0 or float(finite.max() - finite.min()) < flat_range)
    index = 0
    flat = np.zeros(values.size, dtype=bool)
    while index < len(block_flat):
        if not block_flat[index]:
            index += 1
            continue
        end_block = index + 1
        while end_block < len(block_flat) and block_flat[end_block]:
            end_block += 1
        start = index * block
        end = min(values.size, end_block * block)
        if (end - start) / fs >= flat_seconds:
            flat[start:end] = True
        index = end_block
    return usable & ~flat


def contractions_on_usable_uc(
    uc: np.ndarray | None,
    fs: float,
    mask: np.ndarray | None = None,
) -> list[tuple[int, int, int]]:
    """Detect contractions after unusable UC samples are removed."""
    if uc is None:
        return []
    values = np.asarray(uc, dtype=float).copy()
    usable = usable_uc_mask(values, fs) if mask is None else np.asarray(mask, dtype=bool)
    if usable.size != values.size:
        raise ValueError("usable UC mask length does not match the UC signal")
    values[~usable] = np.nan
    found = detect_contractions(values, fs)
    return [item for item in found if usable[item[1]]]


def deceleration_share(
    contractions: list[tuple[int, int, int]],
    events: list[tuple[int, int, str]],
    fs: float,
    kinds: set[str],
    after_seconds: float | None = None,
) -> float | None:
    """Share of contractions with a matching deceleration.

    A match runs from the contraction start to ``after_seconds`` after its end.
    """
    if not contractions:
        return None
    limits = reference_limits()
    if after_seconds is None:
        after_seconds = limits["match_after_contraction_seconds"]
    extra = int(round(after_seconds * fs))
    selected = [event for event in events if event[2] in kinds]
    matched = 0
    for start, _peak, end in contractions:
        right = end + extra
        if any(not (d_end <= start or d_start >= right) for d_start, d_end, _kind in selected):
            matched += 1
    return matched / len(contractions)


def repetition_is_repetitive(
    share: float | None,
    usable_minutes: float,
    n_contractions: int,
) -> bool | None:
    """Return whether decelerations are repetitive, or None if that cannot be judged."""
    limits = reference_limits()
    if (
        share is None
        or usable_minutes < limits["min_usable_uc_minutes"]
        or n_contractions < limits["min_contractions"]
    ):
        return None
    return share > limits["repetitive_share"]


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
    prolonged_seconds: float = PROLONGED_SECONDS,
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
        if duration >= prolonged_seconds:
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
    end: int | None = None,
    prolonged_seconds: float = PROLONGED_SECONDS,
    fixed_end: bool = False,
) -> FeatureSet:
    """Preprocess FHR and compute the feature set on the last window.

    ``uc`` is windowed to the same end of the recording but zeros are kept,
    because 0 is a valid contraction-channel resting value. Outcome fields
    are not an input to this function. ``end`` and ``fixed_end`` select the
    inputs-4 window that ends at Pos. II.st.
    """
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    if fixed_end:
        if end is None:
            raise ValueError("fixed_end needs an end sample")
        width = int(round(minutes * 60.0 * fs))
        start = max(0, end - width)
        fhr_window = filled[start:end]
        if fhr_window.size == 0:
            raise ValueError("analysis window is empty")
    else:
        search = filled if end is None else filled[:end]
        fhr_window, found_end = extract_last_complete_window(search, fs=fs, minutes=minutes)
        end = found_end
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
    counts = deceleration_counts(
        fhr_window, uc_window, fs, baseline, prolonged_seconds=prolonged_seconds
    )
    invalid = float(np.mean(~np.isfinite(fhr_window)))
    variability = variability_bpm(fhr_window, fs, baseline=baseline)
    if not np.isfinite(variability):
        raise ValueError("variability could not be computed on the analysis window")
    category = reference_category(
        fhr,
        uc,
        fs,
        end=end,
        max_gap_seconds=max_gap_seconds,
        prolonged_seconds=prolonged_seconds,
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


def minute_variability_bpm(
    fhr: np.ndarray,
    fs: float,
    baseline: float,
    band_bpm: float = 20.0,
) -> list[float]:
    """Per-minute variability amplitudes, skipping minutes with too little signal."""
    values = np.asarray(fhr, dtype=float)
    minute = max(1, int(round(fs * 60.0)))
    amplitudes: list[float] = []
    for start in range(0, values.size - minute + 1, minute):
        segment = values[start : start + minute]
        segment = segment[np.isfinite(segment) & (np.abs(segment - baseline) <= band_bpm)]
        if segment.size < minute * 0.4:
            continue
        amplitudes.append(float(np.percentile(segment, 90) - np.percentile(segment, 10)))
    return amplitudes


def deceleration_events(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    baseline: float,
    prolonged_seconds: float = PROLONGED_SECONDS,
) -> list[tuple[int, int, str]]:
    """Return ``(start, end, kind)`` for each deceleration on ``fhr``."""
    values = np.asarray(fhr, dtype=float)
    below = np.isfinite(values) & (values <= baseline - ACCEL_DECEL_BPM)
    contractions = [] if uc is None else detect_contractions(uc, fs)
    events: list[tuple[int, int, str]] = []
    for start, end in _runs(below):
        duration = (end - start) / fs
        if duration < MIN_EVENT_SECONDS or duration >= BASELINE_CHANGE_SECONDS:
            continue
        segment = values[start:end]
        nadir = start + int(np.nanargmin(segment))
        onset_to_nadir = (nadir - start) / fs
        if duration >= prolonged_seconds:
            kind = "prolonged"
        elif onset_to_nadir < ABRUPT_SECONDS:
            kind = "variable"
        else:
            kind = _kind_from_timing(nadir, contractions, fs)
        events.append((start, end, kind))
    return events


def _minute_medians(segment: np.ndarray, fs: float) -> list[float]:
    """Median finite FHR in each minute that has enough signal."""
    values = np.asarray(segment, dtype=float)
    minute = max(1, int(round(fs * 60.0)))
    medians: list[float] = []
    for start in range(0, values.size - minute + 1, minute):
        chunk = values[start : start + minute]
        finite = chunk[np.isfinite(chunk)]
        if finite.size < minute * 0.4:
            continue
        medians.append(float(np.median(finite)))
    return medians


def reference_summary(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    end: int | None = None,
    max_minutes: float = 60.0,
    max_gap_seconds: float = 15.0,
    prolonged_seconds: float = PROLONGED_SECONDS,
    baseline: float | None = None,
) -> dict[str, float | int | bool | str]:
    """Duration measurements on up to ``max_minutes`` ending at ``end``.

    These are the inputs to the FIGO 2015 reference label. They are safe to
    show a model. The label itself is not. ``baseline`` replaces the estimate
    from the segment; inputs-5 passes its own.
    """
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    if end is None:
        _window, end = extract_last_complete_window(filled, fs=fs, minutes=10.0)
    max_samples = int(round(max_minutes * 60.0 * fs))
    start = max(0, end - max_samples)
    segment = filled[start:end]
    if segment.size == 0 or not np.isfinite(segment).any():
        raise ValueError("reference segment has no finite FHR samples")
    if uc is None:
        uc_segment = None
    else:
        uc_values = np.asarray(uc, dtype=float)
        uc_segment = uc_values[start:end]
    if baseline is None:
        baseline = baseline_fhr(segment)
    variability = variability_bpm(segment, fs, baseline=baseline)
    minutes = minute_variability_bpm(segment, fs, baseline)
    reduced = float(sum(1 for value in minutes if value < 5.0))
    increased = float(sum(1 for value in minutes if value > 25.0))
    events = deceleration_events(
        segment, uc_segment, fs, baseline, prolonged_seconds=prolonged_seconds
    )
    concerning = [event for event in events if event[2] in {"late", "prolonged"}]
    contractions = [] if uc_segment is None else detect_contractions(uc_segment, fs)
    repetitive = bool(contractions) and len(concerning) > 0.5 * len(contractions)
    if concerning:
        span = (concerning[-1][1] - concerning[0][0]) / fs / 60.0
    else:
        span = 0.0
    longest = max(((event[1] - event[0]) / fs / 60.0 for event in events), default=0.0)
    counts = {"early": 0, "late": 0, "variable": 0, "prolonged": 0}
    for _start, _end, kind in events:
        counts[kind] += 1
    medians = _minute_medians(segment, fs)
    category = figo_category(
        baseline_bpm=baseline,
        variability_bpm=variability,
        reduced_variability_minutes=reduced,
        increased_variability_minutes=increased,
        n_early=counts["early"],
        n_late=counts["late"],
        n_variable=counts["variable"],
        n_prolonged=counts["prolonged"],
        repetitive_late_or_prolonged=repetitive,
        late_or_prolonged_span_minutes=span,
        longest_decel_minutes=longest,
    )
    return {
        "reference_window_minutes": float(segment.size / fs / 60.0),
        "baseline_bpm": baseline,
        "variability_bpm": variability,
        "reduced_variability_minutes": reduced,
        "increased_variability_minutes": increased,
        "n_early": counts["early"],
        "n_late": counts["late"],
        "n_variable": counts["variable"],
        "n_prolonged": counts["prolonged"],
        "n_repetitive_late_or_prolonged": len(concerning) if repetitive else 0,
        "late_or_prolonged_span_minutes": span,
        "longest_decel_minutes": longest,
        "tachycardia_minutes": float(sum(1 for value in medians if value > 160.0)),
        "bradycardia_minutes": float(sum(1 for value in medians if value < 110.0)),
        "figo_category": category,
    }


def reference2_summary(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    end: int | None = None,
    max_minutes: float = 60.0,
    max_gap_seconds: float = 15.0,
    match_after_contraction_seconds: float | None = None,
    min_usable_uc_minutes: float | None = None,
    prolonged_seconds: float = PROLONGED_SECONDS,
    baseline: float | None = None,
) -> dict[str, float | int | bool | str | None]:
    """Reference-2 measurements and label on the same window as reference-1.

    Contractions and deceleration matches use only usable UC. The returned
    label may be ``undetermined``. This function does not change reference-1.
    """
    base = reference_summary(
        fhr,
        uc,
        fs,
        end=end,
        max_minutes=max_minutes,
        max_gap_seconds=max_gap_seconds,
        prolonged_seconds=prolonged_seconds,
        baseline=baseline,
    )
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    if end is None:
        _window, end = extract_last_complete_window(filled, fs=fs, minutes=10.0)
    max_samples = int(round(max_minutes * 60.0 * fs))
    start = max(0, end - max_samples)
    segment = filled[start:end]
    uc_segment = None if uc is None else np.asarray(uc, dtype=float)[start:end]
    baseline = float(base["baseline_bpm"])
    events = deceleration_events(
        segment, uc_segment, fs, baseline, prolonged_seconds=prolonged_seconds
    )
    limits = reference_limits()
    if match_after_contraction_seconds is None:
        match_after_contraction_seconds = limits["match_after_contraction_seconds"]
    if min_usable_uc_minutes is None:
        min_usable_uc_minutes = limits["min_usable_uc_minutes"]
    if uc_segment is None:
        mask = np.zeros(segment.size, dtype=bool)
        contractions: list[tuple[int, int, int]] = []
        usable_minutes = 0.0
    else:
        mask = usable_uc_mask(uc_segment, fs)
        contractions = contractions_on_usable_uc(uc_segment, fs, mask)
        usable_minutes = float(mask.sum() / fs / 60.0)
    usable_events = [
        event
        for event in events
        if mask.size == segment.size and mask[min(event[0], mask.size - 1) : event[1]].any()
    ] if mask.size else []
    share_concerning = deceleration_share(
        contractions,
        usable_events,
        fs,
        {"late", "variable", "prolonged"},
        after_seconds=match_after_contraction_seconds,
    )
    share_late = deceleration_share(
        contractions,
        usable_events,
        fs,
        {"late", "prolonged"},
        after_seconds=match_after_contraction_seconds,
    )
    n_contractions = len(contractions)
    concerning_count = int(base["n_late"]) + int(base["n_variable"]) + int(base["n_prolonged"])
    can_judge = (
        usable_minutes >= min_usable_uc_minutes
        and n_contractions >= limits["min_contractions"]
        and share_concerning is not None
    )
    if concerning_count == 0:
        repetitive_concerning = False
        repetitive_late = False
    elif not can_judge:
        repetitive_concerning = None
        repetitive_late = None
    else:
        repetitive_concerning = bool(share_concerning > limits["repetitive_share"])
        repetitive_late = bool(share_late is not None and share_late > limits["repetitive_share"])
    category = figo_category_reference2(
        baseline_bpm=float(base["baseline_bpm"]),
        variability_bpm=float(base["variability_bpm"]),
        reduced_variability_minutes=float(base["reduced_variability_minutes"]),
        increased_variability_minutes=float(base["increased_variability_minutes"]),
        n_late=int(base["n_late"]),
        n_variable=int(base["n_variable"]),
        n_prolonged=int(base["n_prolonged"]),
        repetitive_concerning=repetitive_concerning,
        repetitive_late_or_prolonged=repetitive_late,
        late_or_prolonged_span_minutes=float(base["late_or_prolonged_span_minutes"]),
        longest_decel_minutes=float(base["longest_decel_minutes"]),
    )
    return {
        "reference_scheme": "reference-2",
        "usable_uc_minutes": usable_minutes,
        "n_contractions_60min": n_contractions if uc_segment is not None else None,
        "deceleration_share": share_concerning,
        "late_or_prolonged_share": share_late,
        "repetitive_concerning": repetitive_concerning,
        "repetitive_late_or_prolonged": repetitive_late,
        "match_after_contraction_seconds": match_after_contraction_seconds,
        "min_usable_uc_minutes": min_usable_uc_minutes,
        "figo_category_reference2": category,
        "figo_category_reference1": base["figo_category"],
    }


def reference_category(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    end: int | None = None,
    max_minutes: float = 60.0,
    max_gap_seconds: float = 15.0,
    prolonged_seconds: float = PROLONGED_SECONDS,
) -> Category:
    """FIGO 2015 reference label on up to ``max_minutes`` of signal ending at ``end``.

    Features stay on the last 10-minute window. The reference uses the longer
    segment so duration checks (reduced variability, repeated decelerations)
    can actually be met. If fewer than 30 minutes are available, the label
    uses whatever usable signal ends at the same point.
    """
    summary = reference_summary(
        fhr,
        uc,
        fs,
        end=end,
        max_minutes=max_minutes,
        max_gap_seconds=max_gap_seconds,
        prolonged_seconds=prolonged_seconds,
    )
    category = summary["figo_category"]
    if category not in {"normal", "suspicious", "pathological"}:
        raise ValueError(f"unexpected reference category: {category}")
    return category  # type: ignore[return-value]


def shannon_entropy_bpm(fhr: np.ndarray) -> float:
    """Shannon entropy, in bits, of finite FHR samples rounded to 1 bpm bins."""
    finite = np.asarray(fhr, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        return float("nan")
    _bins, counts = np.unique(np.rint(finite).astype(int), return_counts=True)
    probability = counts / counts.sum()
    return float(-np.sum(probability * np.log2(probability)))


def _window_feature_row(
    fhr_window: np.ndarray,
    uc_window: np.ndarray | None,
    fs: float,
    prolonged_seconds: float = PROLONGED_SECONDS,
) -> dict[str, float]:
    baseline = baseline_fhr(fhr_window)
    counts = deceleration_counts(
        fhr_window, uc_window, fs, baseline, prolonged_seconds=prolonged_seconds
    )
    variability = variability_bpm(fhr_window, fs, baseline=baseline)
    stv = short_term_variability_ms(fhr_window)
    entropy = shannon_entropy_bpm(fhr_window)
    if not np.isfinite(stv) or not np.isfinite(variability) or not np.isfinite(entropy):
        raise ValueError("window features are incomplete")
    return {
        "baseline_bpm": baseline,
        "stv_ms": stv,
        "variability_bpm": variability,
        "n_accelerations": float(count_accelerations(fhr_window, fs, baseline)),
        "n_early": float(counts["early"]),
        "n_late": float(counts["late"]),
        "n_variable": float(counts["variable"]),
        "n_prolonged": float(counts["prolonged"]),
        "invalid_fraction": float(np.mean(~np.isfinite(fhr_window))),
        "entropy_bits": entropy,
    }


def compute_model_features(
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    n_windows: int = 3,
    minutes: float = 10.0,
    max_gap_seconds: float = 15.0,
    end: int | None = None,
    prolonged_seconds: float = PROLONGED_SECONDS,
) -> dict[str, float]:
    """Average model features over up to ``n_windows`` consecutive 10-minute windows.

    The last window is the same one used by :func:`compute_features`. Earlier
    windows are included only when they have more than half of their FHR
    samples finite. Counts are averaged, not summed, so a record with one
    usable window stays on the same scale as a record with three.
    """
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    if end is None:
        _last, end = extract_last_complete_window(filled, fs=fs, minutes=minutes)
    width = int(round(minutes * 60.0 * fs))
    rows: list[dict[str, float]] = []
    uc_values = None if uc is None else np.asarray(uc, dtype=float)
    for index in range(n_windows):
        window_end = end - index * width
        window_start = window_end - width
        if window_start < 0:
            break
        fhr_window = filled[window_start:window_end]
        if float(np.mean(np.isfinite(fhr_window))) <= 0.5:
            continue
        uc_window = None if uc_values is None else uc_values[window_start:window_end]
        try:
            rows.append(
                _window_feature_row(
                    fhr_window, uc_window, fs, prolonged_seconds=prolonged_seconds
                )
            )
        except ValueError:
            continue
    if not rows:
        raise ValueError("no usable 10-minute window for model features")
    keys = rows[0].keys()
    return {key: float(np.mean([row[key] for row in rows])) for key in keys}
