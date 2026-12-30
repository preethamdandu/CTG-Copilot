"""Read a whole hour with the rules of a candidate version. The modules that the website uses are copied, not changed. Research only, not for clinical use."""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import lru_cache
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np

from ctg.features import ACCEL_DECEL_BPM
from scripts.held_line import held_line
from viewer import measure, next_reading

Settings = dict[str, Any]
LINES: dict[str, Callable[..., np.ndarray]] = {"window": next_reading.median_line, "accept": held_line}  # by the first setting of a line


def line_points(rate: np.ndarray, settings: Settings) -> np.ndarray:
    """The baseline every 10 seconds. ``rate`` has one value per second. No settings: the present one."""
    return LINES[next(iter(settings))](rate, **settings) if settings else measure.baseline_line(rate)


@lru_cache(maxsize=8)
def _display(text: str) -> ModuleType:
    line, falls, rises = json.loads(text)
    changed: dict[str, Any] = {}
    if line:
        changed["baseline_line"] = lambda rate: line_points(rate, line)
    if falls:
        changed["find_falls"] = lambda rate, base, fs, bpm=ACCEL_DECEL_BPM: next_reading.find_falls(rate, base, fs, **falls) if bpm == ACCEL_DECEL_BPM else measure.find_falls(rate, base, fs, bpm)
    if rises:
        changed["find_accelerations"] = lambda rate, base, fs: next_reading.find_rises(rate, base, fs, **rises)
    rules = SimpleNamespace(**{name: value for name, value in vars(measure).items() if not name.startswith("__")} | changed)
    return next_reading._copy("display", measure=rules, hour=next_reading._copy("hour", measure=rules))


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int, line: Settings, falls: Settings, rises: Settings) -> dict[str, Any]:
    """As ``viewer.hour.read_hour``."""
    result: dict[str, Any] = _display(json.dumps([line, falls, rises])).hour.read_hour(fhr, uc, fs, end)
    return result


def read_recording(fhr: np.ndarray, uc: np.ndarray | None, fs: float, stage_two: int | None, line: Settings, falls: Settings, rises: Settings) -> dict[str, Any]:
    """As ``viewer.display.read_recording``."""
    result: dict[str, Any] = _display(json.dumps([line, falls, rises])).read_recording(fhr, uc, fs, stage_two)
    return result
