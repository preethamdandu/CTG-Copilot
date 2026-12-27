"""Deceleration features defined in evals/NEW_FEATURES.md. Not sent to the agent."""

from __future__ import annotations

import numpy as np

from ctg.features import ACCEL_DECEL_BPM, baseline_fhr, variability_bpm
from ctg.inputs5 import analysis_window
from ctg.window import INPUTS4_MINUTES

NEW_FEATURE_NAMES = (
    "decel_depth_mean_bpm",
    "decel_duration_mean_seconds",
    "decel_recovery_mean_seconds",
    "minutes_below_baseline",
    "decel_variability_bpm",
    "half_change_baseline_bpm",
    "half_change_variability_bpm",
    "half_change_minutes_below",
)
RECOVERED_BPM = 5.0
SMOOTH_SECONDS = 15.0


def _recovery_samples(fhr: np.ndarray, baseline: np.ndarray, nadir: int) -> int:
    """Samples from the nadir to recovery, a missing sample, or the window end."""
    later = fhr[nadir:]
    stop = ~np.isfinite(later) | (later >= baseline[nadir:] - RECOVERED_BPM)
    return int(np.argmax(stop)) if stop.any() else later.size


def _event_variability(values: np.ndarray, fs: float) -> float:
    kernel = np.ones(int(round(SMOOTH_SECONDS * fs)) + 1)
    # Slice the full convolution: "same" returns the kernel length for a shorter event.
    center = slice(kernel.size // 2, kernel.size // 2 + values.size)
    total = np.convolve(values, kernel)[center]
    mean = total / np.convolve(np.ones(values.size), kernel)[center]
    low, high = np.percentile(values - mean, [10, 90])
    return float(high - low)


def deceleration_features(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, float]:
    """Compute the eight features on the 60 minutes ending at ``end``."""
    # Cutting first keeps a gap at the window start from being filled by earlier signal.
    start = max(0, end - int(round(INPUTS4_MINUTES * 60.0 * fs)))
    cut_uc = None if uc is None else np.asarray(uc, dtype=float)[start:end]
    window = analysis_window(np.asarray(fhr, dtype=float)[start:end], cut_uc, fs, end - start)
    values, baseline = window.fhr, window.baseline
    below = np.isfinite(values) & (values <= baseline - ACCEL_DECEL_BPM)
    out = dict.fromkeys(NEW_FEATURE_NAMES, 0.0)
    out["minutes_below_baseline"] = float(below.sum() / fs / 60.0)
    out["decel_variability_bpm"] = float("nan")
    events = window.events()
    if events:
        nadirs = [first + int(np.argmin(values[first:last])) for first, last, _kind in events]
        out["decel_depth_mean_bpm"] = float(np.mean([baseline[n] - values[n] for n in nadirs]))
        out["decel_duration_mean_seconds"] = float(np.mean([last - first for first, last, _ in events]) / fs)
        out["decel_recovery_mean_seconds"] = float(
            np.mean([_recovery_samples(values, baseline, n) for n in nadirs]) / fs
        )
        out["decel_variability_bpm"] = float(
            np.median([_event_variability(values[first:last], fs) for first, last, _ in events])
        )
    middle = values.size // 2
    halves = (values[:middle], values[middle:])
    if all(np.isfinite(half).any() for half in halves):
        levels = [baseline_fhr(half) for half in halves]
        spread = [variability_bpm(half, fs, baseline=b) for half, b in zip(halves, levels, strict=True)]
        out["half_change_baseline_bpm"] = levels[1] - levels[0]
        out["half_change_variability_bpm"] = spread[1] - spread[0]
        out["half_change_minutes_below"] = float((below[middle:].sum() - below[:middle].sum()) / fs / 60.0)
    else:
        for name in NEW_FEATURE_NAMES[5:]:
            out[name] = float("nan")
    return out
