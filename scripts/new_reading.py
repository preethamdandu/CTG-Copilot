"""Candidate rules for the baseline, falls and accelerations. Written down in docs/expert_versions.md before they were scored.

Only numpy, the present rules in viewer/measure.py and ctg/ are used, so that a version could run in the browser. The website does not use this
file. The baseline follows the published idea of a weighted median (Boudet and others, Comput Biol Med 2019;114:103468), as our own program
from the abstract. Research only, not for clinical use.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ctg.features import ACCEL_DECEL_BPM, MIN_EVENT_SECONDS, _runs
from viewer import measure

STEP = measure.GRID_SECONDS
LEVELS = np.arange(40, 222)
LEAST_WEIGHT = 0.02
FIRST_TRIM, TRIMS = 30.0, 5
FAR = 1e-6  # weight of signal outside the window, so that a long gap still has a line


def movement(rate: np.ndarray) -> np.ndarray:
    """How far the 15-second mean moves in the minute around each second. ``inf`` where that is not known."""
    smooth = measure.moving_mean(rate, measure.SMOOTH_SECONDS)
    low, high = measure._lowest(smooth, 61), -measure._lowest(-smooth, 61)
    return np.where(np.isfinite(smooth) & np.isfinite(low) & np.isfinite(high), high - low, np.inf)


def steady_weight(rate: np.ndarray, steady: float) -> np.ndarray:
    return np.maximum(np.exp(-((movement(rate) / steady) ** 2)), LEAST_WEIGHT)


FIRST_LINE = {"window": 900, "steady": 15, "trim": 18}
MEANS = (60, 180, 600, 1200)  # seconds


def features(rate: np.ndarray) -> np.ndarray:
    """One row per second for the trained weight. Rows without a 15-second mean are 0."""
    smooth = measure.moving_mean(rate, measure.SMOOTH_SECONDS)
    line = median_line(rate, **FIRST_LINE)
    line = np.interp(np.arange(rate.size), np.arange(line.size) * STEP, line)
    apart = [(smooth - line) / 10]
    for width in MEANS:
        valid = np.isfinite(rate)
        kernel = np.ones(min(width, rate.size))
        slow = np.convolve(np.where(valid, rate, 0.0), kernel, "same") / np.maximum(np.convolve(valid, kernel, "same"), 1)
        apart.append((smooth - slow) / 10)
    moved = [np.minimum(movement(rate), 60) / 10]
    low, high = measure._lowest(smooth, 301), -measure._lowest(-smooth, 301)
    moved.append(np.minimum(np.where(np.isfinite(low) & np.isfinite(high), high - low, 60), 60) / 10)
    change = np.abs(np.r_[smooth[15:], np.full(15, np.nan)] - np.r_[np.full(15, np.nan), smooth[:-15]]) / 10
    table = np.column_stack([*apart, *(np.abs(a) for a in apart), *(a**2 for a in apart), *moved, np.where(np.isfinite(change), change, 0.0)])
    return np.where(np.isfinite(smooth)[:, None], table, 0.0)


@dataclass(frozen=True)
class Model:
    """Logistic regression for the chance that a second is baseline."""

    middle: np.ndarray
    scale: np.ndarray
    weights: np.ndarray  # the last one is the constant

    def chance(self, table: np.ndarray) -> np.ndarray:
        score = (table - self.middle) / self.scale @ self.weights[:-1] + self.weights[-1]
        return 1 / (1 + np.exp(-np.clip(score, -30, 30)))


def train(table: np.ndarray, baseline: np.ndarray, penalty: float = 1.0, steps: int = 25) -> Model:
    """Newton steps on the penalised likelihood. ``baseline`` is 1 where the experts marked no event."""
    middle, scale = table.mean(axis=0), np.maximum(table.std(axis=0), 1e-6)
    x = np.column_stack([(table - middle) / scale, np.ones(len(table))])
    ridge = np.diag(np.r_[np.full(table.shape[1], penalty), 1e-6])
    weights = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(x @ weights, -30, 30)))
        step = np.linalg.solve(x.T @ (x * (p * (1 - p))[:, None]) + ridge, x.T @ (baseline - p) - ridge @ weights)
        weights = weights + step
        if np.abs(step).max() < 1e-6:
            break
    return Model(middle, scale, weights)


def _medians(rate: np.ndarray, weight: np.ndarray, near: np.ndarray) -> np.ndarray:
    """The weighted median around each point of the line. ``near``: weight of each 10-second block for each point."""
    known = np.flatnonzero(np.isfinite(rate))
    level = np.clip(np.round(rate[known]).astype(int) - LEVELS[0], 0, LEVELS.size - 1)
    blocks = np.zeros((near.shape[1], LEVELS.size))
    np.add.at(blocks, (known // STEP, level), weight[known])
    share = near @ blocks
    total = np.cumsum(share, axis=1)
    half = total[:, -1] / 2
    k = np.argmax(total >= half[:, None], axis=1)
    row = np.arange(k.size)
    before = total[row, k] - share[row, k]
    return LEVELS[k] - 0.5 + (half - before) / share[row, k]


def median_line(rate: np.ndarray, window: float, steady: float = 15.0, trim: float = 12.0, weight: np.ndarray | None = None) -> np.ndarray:
    """The baseline every 10 seconds. ``rate`` has one point per second. ``weight`` replaces the steadiness of the signal."""
    if not np.isfinite(rate).any():
        raise ValueError("no finite FHR samples for baseline")
    if weight is None:
        weight = steady_weight(rate, steady)
    seconds = np.arange(rate.size)
    points = seconds[::STEP]
    apart = np.abs(points[:, None] - (points[None, :] + STEP / 2))
    near = np.where(apart <= window / 2, np.exp(-((apart / (window / 4)) ** 2) / 2), 0.0) + FAR
    line = _medians(rate, weight, near)
    for width in np.geomspace(FIRST_TRIM, trim, TRIMS):
        away = np.where(np.isfinite(rate), rate, 0.0) - np.interp(seconds, points, line)
        line = _medians(rate, weight * np.maximum(np.exp(-((away / width) ** 2)), 1e-9), near)
    return np.round(line, 1)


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


def _came_back(away: np.ndarray, fs: float, seconds: float) -> bool:
    """Whether the rate is near the baseline for this long between two falls."""
    width = int(round(seconds * fs))
    if away.size < width:
        return False
    parts = np.lib.stride_tricks.sliding_window_view(away, width)
    whole = parts[np.isfinite(parts).all(axis=1)]
    return bool(whole.size and whole.mean(axis=1).max() >= -measure.RETURN_BPM)


def find_falls(rate: np.ndarray, line: np.ndarray, fs: float, join: float, back_seconds: float, low: float, made: tuple[np.ndarray, np.ndarray] | None = None) -> list[measure.Fall]:
    """The rules of ``measure.find_falls`` with other limits. ``low``: least seconds at 15 bpm or more below the baseline."""
    curve, lowest = made or curves(rate, fs)
    away = curve - line
    groups: list[list[int]] = []
    for first, last in measure._outside(curve, line, fs, -1):
        start = first - measure._edge(away, fs, first - 1, -1) if first else 0
        end = last + measure._edge(away, fs, last, 1)
        if groups:
            before = groups[-1]
            apart = _came_back((rate - line)[before[2] : first], fs, back_seconds)
            if ((first - before[2]) / fs < join and not apart) or (start < before[1] and not (apart and back_seconds < measure.RETURN_SECONDS)):
                before[1:] = [max(before[1], end), last, before[3] + last - first]
                continue
            start = max(start, before[1])
        groups.append([start, end, last, last - first])
    falls = []
    for start, end, _last, under in groups:
        if (end - start) / fs >= MIN_EVENT_SECONDS and under / fs >= low:
            k = start + int(np.nanargmin(lowest[start:end]))
            falls.append(measure.Fall(start / fs, end / fs, k / fs, float(lowest[k])))
    return falls
