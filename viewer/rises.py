"""Version 5 of the readings, SWITCHED OFF: no page and no live file in viewer/ uses it.

Only accelerations change: they are measured like falls, from leaving the baseline to the return. The baseline and the falls are those of the
present code. It passed the rules written for it (docs/expert_versions.md, docs/safety_check.md), on recordings that were seen while it was made.
The blind test has not been done. Needs only numpy and ctg/, like the present code. Research only, not for clinical use.
"""

from __future__ import annotations

import importlib.util
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np

from ctg.features import MIN_EVENT_SECONDS
from viewer import measure

RISES: dict[str, Any] = {"back": 5, "high": 5, "join": 0}


def curves(rate: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    """The 3-second middle curve and the lowest values, as in ``measure.find_falls``."""
    smooth = measure.without_jumps(rate, fs)
    curve = measure.moving_median(smooth, fs, measure.CURVE_SECONDS)
    return curve, np.fmin(measure.moving_median(smooth, fs, measure.LOWEST_SECONDS), curve)


def _back(away: np.ndarray, fs: float, start: int, step: int, back: float) -> int:
    """Samples from ``start``, in the direction of ``step``, until the curve is within ``back`` bpm of the baseline or missing."""
    part = away[start::step][: int(round(measure.EDGE_SECONDS * fs))] if start >= 0 else away[:0]
    done = np.flatnonzero(~(part > back))
    return int(done[0]) if done.size else part.size


def find_rises(rate: np.ndarray, line: np.ndarray, fs: float, back: float, high: float, join: float, made: tuple[np.ndarray, np.ndarray] | None = None) -> list[tuple[float, float]]:
    """Accelerations from leaving the baseline to the return, in seconds. ``high``: least seconds at 15 bpm or more."""
    curve, _lowest = made or curves(rate, fs)
    away = curve - line
    groups: list[list[int]] = []  # start, end, end at the 15 bpm line, samples at 15 bpm or more
    for first, last in measure._outside(curve, line, fs, 1):
        start, end = first - _back(away, fs, first - 1, -1, back), last + _back(away, fs, last, 1, back)
        if groups and (start < groups[-1][1] or (first - groups[-1][2]) / fs < join):
            groups[-1][1:] = [max(end, groups[-1][1]), last, groups[-1][3] + last - first]
        else:
            groups.append([start, end, last, last - first])
    return [(a / fs, b / fs) for a, b, _last, over in groups if MIN_EVENT_SECONDS <= (b - a) / fs < measure.LEVEL_SECONDS and over / fs >= high]


def _copy(name: str, **changed: Any) -> ModuleType:
    """A second copy of a module of viewer/ that uses other rules. The one that the pages use is not touched."""
    spec = importlib.util.find_spec(f"viewer.{name}")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    vars(module).update(changed)
    return module


RULES = SimpleNamespace(
    **{name: value for name, value in vars(measure).items() if not name.startswith("__")}
    | {"find_accelerations": lambda rate, line, fs: find_rises(rate, line, fs, **RISES)}
)
_hour = _copy("hour", measure=RULES)
_display = _copy("display", measure=RULES, hour=_hour)


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    """As ``viewer.display.read_hour``."""
    return _display.read_hour(fhr, uc, fs, end)


def read_recording(fhr: np.ndarray, uc: np.ndarray | None, fs: float, stage_two: int | None) -> dict[str, Any]:
    """As ``viewer.display.read_recording``."""
    return _display.read_recording(fhr, uc, fs, stage_two)
