"""One hour of a recording: the trace and the marks on it. All rules come from ctg/."""

from __future__ import annotations

from typing import Any

import numpy as np

from ctg.features import _runs, usable_uc_mask
from ctg.inputs5 import LOCAL_BASELINE_STEP_SECONDS, Inputs5Window, analysis_window


def _series(values: np.ndarray, step: int) -> list[float | None]:
    return [None if np.isnan(v) else round(float(v), 1) for v in values[::step]]


def _seconds(start: int, end: int, fs: float) -> dict[str, int]:
    return {"start": round(start / fs), "end": round(end / fs)}


def _trace(window: Inputs5Window, uc: np.ndarray) -> dict[str, Any]:
    """One point per second, and the baseline every 15 seconds."""
    step = int(window.fs)
    return {
        "fhr": _series(window.fhr, step),
        "uc": _series(uc, step),
        "baseline": _series(window.baseline, step * int(LOCAL_BASELINE_STEP_SECONDS)),
        "uc_unusable": [_seconds(a, b, window.fs) for a, b in _runs(~usable_uc_mask(uc, window.fs))],
        "decelerations": [_seconds(a, b, window.fs) | {"kind": kind} for a, b, kind in window.events()],
    }


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    """Read up to 60 minutes ending at sample ``end``, with the window and events of v7's inputs."""
    window = analysis_window(fhr, uc, fs, end)
    uc_hour = np.full(window.fhr.size, np.nan) if window.uc is None else window.uc
    return {"trace": _trace(window, uc_hour)}
