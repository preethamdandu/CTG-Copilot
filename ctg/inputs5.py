"""Inputs-5: the inputs-4 fields with confirmed bugs fixed. Other records are unchanged.

Same 60 minutes ending at Pos. II.st., same thresholds, same field names. Let b10
and b60 be the inputs-4 baselines of the last 10 and the full 60 minutes. They
conflict when they differ by more than 20 bpm.

A level is sustained when at least 10 minutes of valid signal in the last 20 lie within
15 bpm of it. Ten minutes is the length that defines a baseline change.

1. Deceleration floor. b10 is not sustained, and it is more than 20 bpm lower than both
   b60 and the baseline of the 10 minutes before the last 10. So b10 sits on
   decelerations. Inputs-4 then counts recoveries as accelerations and misses the
   decelerations. Inputs-5 measures the last 10 minutes against b60.
2. Sustained level change. b10 is kept. Inputs-4 measures the whole 60 minutes against
   b60, so it misses decelerations at the new level or reads the new level as a
   deceleration. Inputs-5 uses a local baseline for the 60-minute events.
   Any other conflict is not a confirmed bug and keeps the inputs-4 values.
3. No signal in the last 10 minutes. Inputs-4 returns no features at all. Inputs-5
   returns the 60-minute fields and sets the 10-minute fields to null.
4. Later signal. Inputs-4 can fill a short gap at the window end from a sample after
   the window. Inputs-5 does not.

Research and education only — not medical advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ctg.features import (
    BASELINE_CHANGE_SECONDS,
    PROLONGED_SECONDS_INPUTS4,
    TRIM_BPM,
    baseline_fhr,
    count_accelerations,
    deceleration_counts,
    deceleration_events,
    reference2_summary,
    reference_summary,
    short_term_variability_ms,
    variability_bpm,
)
from ctg.preprocess import fill_short_gaps
from ctg.window import INPUTS4_MINUTES, INPUTS4_SHORT_MINUTES, slice_ending_at

# A run of 10 minutes is a baseline change, not a deceleration (BASELINE_CHANGE_SECONDS).
# A median over 20 minutes ignores any excursion shorter than that.
LOCAL_BASELINE_MINUTES = 20.0
CONFLICT_BPM = 20.0
LOCAL_BASELINE_STEP_SECONDS = 15.0
SHORT_FIELDS = (
    "baseline_bpm",
    "stv_ms",
    "variability_bpm",
    "n_accelerations",
    "n_early",
    "n_late",
    "n_variable",
    "n_prolonged",
)
SHORT_MISSING_REASON = (
    "No usable heart-rate signal in the last 10 minutes, so the 10-minute fields are null. "
    "The 60-minute fields use the earlier signal."
)


def local_baseline(segment: np.ndarray, fs: float) -> np.ndarray:
    """Baseline at every sample, from the nearest 20 minutes of valid signal.

    The 20 minutes stay inside ``segment``: near an edge they shift inward, they
    do not shrink. Each estimate uses the same iterative trimming as inputs-4.
    """
    values = np.asarray(segment, dtype=float)
    finite = np.flatnonzero(np.isfinite(values))
    if finite.size == 0:
        raise ValueError("no finite FHR samples for baseline")
    width = min(finite.size, int(round(LOCAL_BASELINE_MINUTES * 60.0 * fs)))
    step = max(1, int(round(LOCAL_BASELINE_STEP_SECONDS * fs)))
    grid = np.unique(np.r_[np.arange(0, values.size, step), values.size - 1])
    estimates = []
    for center in grid:
        rank = int(np.searchsorted(finite, center))
        low = int(np.clip(rank - width // 2, 0, finite.size - width))
        estimates.append(baseline_fhr(values[finite[low : low + width]]))
    return np.interp(np.arange(values.size), grid, estimates)


@dataclass(frozen=True)
class Inputs5Window:
    """The analysis window and its baselines. Index 0 is the window start.

    ``baseline`` holds one value per sample. It is constant at ``baseline_60min``
    unless ``case`` is ``level_change``. ``case`` is ``none``, ``deceleration_floor``,
    ``level_change``, ``unconfirmed``, or ``no_recent_signal``.
    """

    fs: float
    fhr: np.ndarray
    uc: np.ndarray | None
    baseline: np.ndarray
    baseline_60min: float
    baseline_10min: float | None
    case: str

    @property
    def leveled(self) -> np.ndarray:
        """FHR with the baseline moved to the constant ``baseline_60min``."""
        if self.case != "level_change":
            return self.fhr
        return self.fhr - self.baseline + self.baseline_60min

    def events(self) -> list[tuple[int, int, str]]:
        """Decelerations over the 60 minutes as (start, end, kind)."""
        return deceleration_events(
            self.leveled, self.uc, self.fs, self.baseline_60min, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
        )


def analysis_window(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> Inputs5Window:
    """Fill gaps without later signal, cut the 60 minutes, and settle the baselines."""
    filled = fill_short_gaps(np.asarray(fhr, dtype=float)[:end], fs=fs)
    segment, _start, _end = slice_ending_at(filled, end, fs, INPUTS4_MINUTES)
    uc_window = None
    if uc is not None:
        uc_window, _start, _end = slice_ending_at(np.asarray(uc, dtype=float), end, fs, INPUTS4_MINUTES)
    width = int(round(INPUTS4_SHORT_MINUTES * 60.0 * fs))
    b60 = baseline_fhr(segment)
    baseline = np.full(segment.size, b60)
    b10: float | None = None
    case = "no_recent_signal"
    if np.isfinite(segment[-width:]).any():
        case = "none"
        b10 = baseline_fhr(segment[-width:])
        if abs(b10 - b60) > CONFLICT_BPM:
            recent, earlier = segment[-2 * width :], segment[-2 * width : -width]
            sustained = np.sum(np.abs(recent - b10) <= TRIM_BPM) >= BASELINE_CHANGE_SECONDS * fs
            case = "unconfirmed"
            if sustained:
                case = "level_change"
                baseline = local_baseline(segment, fs)
                baseline[-width:] = b10
            elif (
                b10 < b60
                and np.isfinite(earlier).any()
                and baseline_fhr(earlier) - b10 > CONFLICT_BPM
            ):
                case = "deceleration_floor"
                b10 = b60
    return Inputs5Window(
        fs=fs, fhr=segment, uc=uc_window, baseline=baseline, baseline_60min=b60, baseline_10min=b10, case=case
    )


def _short_fields(window: Inputs5Window) -> dict[str, Any]:
    width = int(round(INPUTS4_SHORT_MINUTES * 60.0 * window.fs))
    fhr = window.fhr[-width:]
    invalid = float(np.mean(~np.isfinite(fhr)))
    baseline = window.baseline_10min
    if baseline is None:
        return {
            **dict.fromkeys(SHORT_FIELDS),
            "invalid_fraction": invalid,
            "short_window_missing_reason": SHORT_MISSING_REASON,
        }
    counts = deceleration_counts(
        fhr,
        None if window.uc is None else window.uc[-width:],
        window.fs,
        baseline,
        prolonged_seconds=PROLONGED_SECONDS_INPUTS4,
    )
    variability = variability_bpm(fhr, window.fs, baseline=baseline)
    return {
        "baseline_bpm": baseline,
        "stv_ms": short_term_variability_ms(fhr),
        "variability_bpm": variability if np.isfinite(variability) else None,
        "n_accelerations": count_accelerations(fhr, window.fs, baseline),
        **{f"n_{kind}": count for kind, count in counts.items()},
        "invalid_fraction": invalid,
    }


def short_window_fields(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    """Return only the 10-minute fields."""
    return _short_fields(analysis_window(fhr, uc, fs, end))


def inputs5_summaries(
    fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return the 10-minute fields, the 60-minute summary, and the reference-2 summary."""
    window = analysis_window(fhr, uc, fs, end)
    args = {
        "end": window.fhr.size,
        "prolonged_seconds": PROLONGED_SECONDS_INPUTS4,
        "baseline": window.baseline_60min,
    }
    summary = reference_summary(window.leveled, window.uc, fs, **args)
    summary2 = reference2_summary(window.leveled, window.uc, fs, **args)
    # Minutes of tachycardia and bradycardia use the measured rate, not the leveled one.
    measured = reference_summary(window.fhr, window.uc, fs, **args)
    for key in ("tachycardia_minutes", "bradycardia_minutes"):
        summary[key] = measured[key]
    return _short_fields(window), summary, summary2
