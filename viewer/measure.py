"""Display measurements of the website: baseline, falls, contractions and alerts.

The rules, with their sources, are in docs/display_rules.md. They were written before they were run
on a recording. The model v7 does not use them. This module also runs in Pyodide, so it needs only
numpy and ctg/. Times are in seconds of the hour. Research only, not for clinical use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ctg.features import ABRUPT_SECONDS, ACCEL_DECEL_BPM, MIN_EVENT_SECONDS, NADIR_ALIGN_SECONDS, _runs
from ctg.preprocess import MIN_VALID_FRACTION

GRID_SECONDS = 10  # one point of the drawn baseline
HORIZONTAL_WEIGHT, OTHER_WEIGHT = 1.0, 0.25
LEVELS = np.arange(40.0, 221.0, 2.0)
LEVEL_SECONDS = 600  # FIGO estimates a baseline over 10 minutes
NEW_LEVEL_COST = 300  # seconds that are 15 bpm or more away
VISIBLE_SECONDS = 120  # ACOG 2025: at least 2 minutes of baseline in 10

STEP_BPM = 3.0  # a change between two points of the line that only a new level can make
RETURN_BPM = 5.0
RETURN_SECONDS = 15
MAX_JOIN_SECONDS = 60
PROLONGED_SECONDS = 180  # FIGO
VERY_PROLONGED_SECONDS = 300  # FIGO
AFTER_CONTRACTION_SECONDS = 30
DECELERATIONS = ("variable", "early", "late", "prolonged", "unclear")

SMOOTH_SECONDS = 15
TONE_SECONDS = 240
CONTRACTION_LINE = 0.30
CONTRACTION_UNITS = 5.0
VALLEY = 0.5
CONTRACTION_SECONDS = 30
MAX_CONTRACTION_SECONDS = 120  # FIGO

SLOW_BPM, FAST_BPM = 100.0, 160.0
RATE_SECONDS = 600
LOW_VARIABILITY, HIGH_VARIABILITY = 5.0, 25.0
LOW_MINUTES, HIGH_MINUTES = 50, 30
VARIABILITY_BAND = 20.0  # as ctg.features.variability_bpm
MINUTE_SIGNAL = 0.4  # as ctg.features.variability_bpm


def per_second(values: np.ndarray, fs: float) -> np.ndarray:
    """Mean of each second. NaN where the second has no signal."""
    step = int(round(fs))
    whole = values[: values.size // step * step].reshape(-1, step)
    count = np.isfinite(whole).sum(axis=1)
    total = np.nansum(whole, axis=1)
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)


def moving_mean(values: np.ndarray, width: int) -> np.ndarray:
    """Centred mean of the finite values. NaN where fewer than half of the points are finite."""
    valid = np.isfinite(values)
    kernel = np.ones(width)
    count = np.convolve(valid, kernel, "same")
    total = np.convolve(np.where(valid, values, 0.0), kernel, "same")
    return np.where(count >= width / 2, total / np.maximum(count, 1), np.nan)


def _windows(values: np.ndarray, width: int) -> np.ndarray:
    """One centred window per point, padded with NaN."""
    left = width // 2
    padded = np.r_[np.full(left, np.nan), values, np.full(width - 1 - left, np.nan)]
    return np.lib.stride_tricks.sliding_window_view(padded, width)


def _lowest(values: np.ndarray, width: int) -> np.ndarray:
    """Centred running minimum that ignores NaN. ``inf`` where the window is empty."""
    return np.where(np.isfinite(_windows(values, width)), _windows(values, width), np.inf).min(axis=1)


# ---- 1. baseline


def horizontal(rate: np.ndarray) -> np.ndarray:
    """Seconds in whose surrounding minute the 15-second mean moves by 15 bpm or less."""
    smooth = moving_mean(rate, SMOOTH_SECONDS)
    low = _lowest(smooth, 61)
    high = -_lowest(-smooth, 61)
    return np.isfinite(smooth) & np.isfinite(low) & (high - low <= ACCEL_DECEL_BPM)


def _parts(rate: np.ndarray, weight: np.ndarray) -> list[tuple[int, int, float]]:
    """The cheapest division into levels, as (start, end, level) in seconds."""
    valid = np.isfinite(rate)
    away = np.abs(np.where(valid, rate, 0.0)[:, None] - LEVELS)
    edges = np.unique(np.r_[np.arange(0, rate.size, GRID_SECONDS), rate.size])

    def summed(values: np.ndarray) -> np.ndarray:
        total = np.cumsum(np.where(valid, weight, 0.0)[:, None] * values, axis=0)
        return np.vstack([np.zeros((1, values.shape[1])), total])[edges]

    cost = summed(np.minimum(away, ACCEL_DECEL_BPM) / ACCEL_DECEL_BPM)
    inside = summed((away <= ACCEL_DECEL_BPM).astype(float))
    known = summed(np.ones((rate.size, 1)))

    last = edges.size - 1
    best = np.full(edges.size, np.inf)
    best[0] = 0.0
    came: list[tuple[int, float]] = [(0, 0.0)] * edges.size
    for end in range(1, edges.size):
        near = inside[end] - inside[:end]
        allowed = (near >= LEVEL_SECONDS) & (near >= (known[end] - known[:end]) / 2)
        if end == last:
            allowed[0] = True  # the whole hour as one level is always possible
        price = np.where(allowed, cost[end] - cost[:end], np.inf)
        level = np.argmin(price, axis=1)
        total = best[:end] + price[np.arange(end), level] + NEW_LEVEL_COST * (np.arange(end) > 0)
        start = int(np.argmin(total))
        best[end] = total[start]
        came[end] = (start, float(LEVELS[level[start]]))
    parts = []
    end = last
    while end > 0:
        start, value = came[end]
        parts.append((int(edges[start]), int(edges[end]), value))
        end = start
    return parts[::-1]


def baseline_line(rate: np.ndarray) -> np.ndarray:
    """The baseline every ``GRID_SECONDS``, rounded as it is drawn. ``rate`` has one point per second."""
    if not np.isfinite(rate).any():
        raise ValueError("no finite FHR samples for baseline")
    weight = np.where(horizontal(rate), HORIZONTAL_WEIGHT, OTHER_WEIGHT)
    grid = np.arange(0, rate.size, GRID_SECONDS)
    line = np.full(grid.size, np.nan)
    for start, end, level in _parts(rate, weight):
        near = np.flatnonzero(np.abs(rate[start:end] - level) <= ACCEL_DECEL_BPM) + start
        here = np.flatnonzero((grid >= start) & (grid < end))
        if near.size == 0:
            line[here] = level
            continue
        width = min(near.size, LEVEL_SECONDS)
        first = np.clip(np.searchsorted(near, grid[here]) - width // 2, 0, near.size - width)
        total = np.r_[0.0, np.cumsum(weight[near] * rate[near])]
        share = np.r_[0.0, np.cumsum(weight[near])]
        line[here] = (total[first + width] - total[first]) / (share[first + width] - share[first])
    return np.round(line, 1)


# ---- 2. falls and accelerations


@dataclass(frozen=True)
class Fall:
    start: float
    end: float
    first_low: float  # lowest point of the first part
    low: float  # lowest point of all parts
    lowest: float  # bpm

    @property
    def seconds(self) -> float:
        return self.end - self.start


def _returned(rate: np.ndarray, line: np.ndarray, fs: float, start: int, end: int) -> bool:
    """Whether the rate truly comes back between two falls: a whole 15 seconds near the baseline."""
    width = int(round(RETURN_SECONDS * fs))
    part = (rate - line)[start:end]
    if part.size < width:
        return False
    part = np.lib.stride_tricks.sliding_window_view(part, width)
    whole = part[np.isfinite(part).all(axis=1)]
    return bool(whole.size and whole.mean(axis=1).max() >= -RETURN_BPM)


def _outside(rate: np.ndarray, line: np.ndarray, fs: float, side: int) -> list[tuple[int, int]]:
    """Runs of 15 bpm or more below (-1) or above (1) the baseline.

    Where the baseline steps to a new level, the slope of the rate is no fall and no rise. So a run
    that touches the step must be outside both levels.
    """
    known = np.isfinite(rate)
    outside = known & (side * (rate - line) >= ACCEL_DECEL_BPM)
    grid = int(round(GRID_SECONDS * fs))
    points = np.r_[line[::grid], line[-1]]
    for k in np.flatnonzero(np.abs(np.diff(points)) > STEP_BPM):
        first, last = max(0, (int(k) - 1) * grid), min(rate.size, (int(k) + 2) * grid)
        both = side * max(side * points[k], side * points[k + 1])
        for start, end in _runs(outside):
            if start < last and end > first:
                outside[start:end] &= side * (rate[start:end] - both) >= ACCEL_DECEL_BPM
    return _runs(outside)


def find_falls(rate: np.ndarray, line: np.ndarray, fs: float) -> list[Fall]:
    groups: list[list[tuple[int, int]]] = []
    for start, end in _outside(rate, line, fs, -1):
        if (end - start) / fs < MIN_EVENT_SECONDS:
            continue
        before = groups[-1][-1][1] if groups else 0
        if groups and (start - before) / fs < MAX_JOIN_SECONDS and not _returned(rate, line, fs, before, start):
            groups[-1].append((start, end))
        else:
            groups.append([(start, end)])
    falls = []
    for group in groups:
        lows = [start + int(np.argmin(rate[start:end])) for start, end in group]
        low = min(lows, key=lambda k: rate[k])
        falls.append(Fall(group[0][0] / fs, group[-1][1] / fs, lows[0] / fs, low / fs, float(rate[low])))
    return falls


def find_accelerations(rate: np.ndarray, line: np.ndarray, fs: float) -> list[tuple[float, float]]:
    runs = _outside(rate, line, fs, 1)
    return [(a / fs, b / fs) for a, b in runs if MIN_EVENT_SECONDS <= (b - a) / fs < LEVEL_SECONDS]


def fall_kind(fall: Fall, contractions: list[Contraction], separable: bool) -> str:
    if fall.seconds > PROLONGED_SECONDS:
        return "prolonged"
    if fall.first_low - fall.start < ABRUPT_SECONDS:
        return "variable"
    near = [c for c in contractions if c.start < fall.end and c.end + AFTER_CONTRACTION_SECONDS >= fall.start]
    if not separable or not near:
        return "unclear"
    lag = fall.low - min(near, key=lambda c: abs(c.peak - fall.low)).peak
    if abs(lag) <= NADIR_ALIGN_SECONDS:
        return "early"
    return "late" if lag > 0 else "unclear"


# ---- 3. contractions


@dataclass(frozen=True)
class Contraction:
    start: float
    peak: float
    end: float

    @property
    def too_long(self) -> bool:
        return self.end - self.start > MAX_CONTRACTION_SECONDS


def _split(height: np.ndarray, start: int, end: int) -> list[tuple[int, int]]:
    """Split a stretch at its deepest valley, as long as there is one."""
    part = height[start:end]
    if part.size >= 2 * CONTRACTION_SECONDS:
        lower_peak = np.minimum(np.maximum.accumulate(part), np.maximum.accumulate(part[::-1])[::-1])
        places = np.arange(CONTRACTION_SECONDS, part.size - CONTRACTION_SECONDS + 1)
        places = places[places < part.size]
        depth = lower_peak[places] - part[places]
        k = int(places[np.argmax(depth)])
        if part[k] <= VALLEY * lower_peak[k]:
            return _split(height, start, start + k) + _split(height, start + k, end)
    return [(start, end)]


def stretches_above_the_line(uc: np.ndarray) -> tuple[list[tuple[int, int]], np.ndarray]:
    """Stretches of one point per second above the line, split at valleys, and the height above the tone."""
    smooth = moving_mean(uc, SMOOTH_SECONDS)
    smooth[~np.isfinite(uc)] = np.nan
    if not np.isfinite(smooth).any():
        return [], smooth
    lowest = _lowest(smooth, TONE_SECONDS + 1)
    tone = -_lowest(np.where(np.isfinite(lowest), -lowest, np.nan), TONE_SECONDS + 1)
    height = smooth - tone
    line = max(CONTRACTION_UNITS, CONTRACTION_LINE * float(np.nanpercentile(height, 95)))
    above = np.isfinite(height) & (height >= line)
    return [part for start, end in _runs(above) for part in _split(height, start, end)], height


def find_contractions(uc: np.ndarray, columns: list[tuple[int, int]]) -> tuple[list[Contraction], list[bool]]:
    """The contractions, and for each column whether they can be separated there.

    ``uc`` has one point per second, with NaN where the signal cannot be used.
    """
    stretches, height = stretches_above_the_line(uc)
    separable = []
    for first, last in columns:
        here = [(min(b, last) - max(a, first), b - a) for a, b in stretches if a < last and b > first]
        clear = [inside for inside, length in here if CONTRACTION_SECONDS <= length <= MAX_CONTRACTION_SECONDS]
        long = [inside for inside, length in here if length > MAX_CONTRACTION_SECONDS]
        short = [inside for inside, length in here if length < CONTRACTION_SECONDS]
        separable.append(not here or (len(clear) > len(long) and sum(clear) >= sum(short)))
    found = [
        Contraction(start, start + int(np.argmax(height[start:end])), end)
        for start, end in stretches
        if end - start >= CONTRACTION_SECONDS
    ]
    return found, separable


# ---- 4. alerts


def _alert(kind: str, start: float, end: float, **more: Any) -> dict[str, Any]:
    return {"kind": kind, "start": int(start), "end": int(np.ceil(end)), **more}


def rate_alerts(rate: np.ndarray, line: np.ndarray) -> list[dict[str, Any]]:
    """``rate`` and ``line`` have one point per second."""
    windows = _windows(rate, 61)
    enough = np.isfinite(windows).sum(axis=1) > 30
    middle = np.full(rate.size, np.nan)
    if enough.any():
        middle[enough] = np.nanmedian(windows[enough], axis=1)
    found = []
    for kind, outside in (
        ("slow", (line < SLOW_BPM) | (np.isfinite(middle) & (middle < SLOW_BPM))),
        ("fast", (line > FAST_BPM) | (np.isfinite(middle) & (middle > FAST_BPM))),
    ):
        for start, end in _runs(outside):
            if end - start > RATE_SECONDS and np.isfinite(rate[start:end]).mean() > MIN_VALID_FRACTION:
                found.append(_alert(kind, start, end))
    return found


def _spread(values: np.ndarray) -> float:
    return float(np.percentile(values, 90) - np.percentile(values, 10))


def minute_spreads(rate: np.ndarray, line: np.ndarray, fs: float) -> list[float | None]:
    """Variability of each minute, by the rule of ``ctg.features.minute_variability_bpm``."""
    width = int(round(60 * fs))
    spreads: list[float | None] = []
    for start in range(0, rate.size - width + 1, width):
        away = (rate - line)[start : start + width]
        away = away[np.isfinite(away) & (np.abs(away) <= VARIABILITY_BAND)]
        spreads.append(_spread(away) if away.size >= MINUTE_SIGNAL * width else None)
    return spreads


def _low_inside(rate: np.ndarray, fs: float, fall: Fall) -> tuple[float, float] | None:
    """The longest part of a fall with variability below 5 bpm, if it is over 3 minutes."""
    width, step = int(round(60 * fs)), int(round(5 * fs))
    first, last = int(fall.start * fs), int(fall.end * fs)
    low = np.zeros(last - first, dtype=bool)
    for start in range(first, last - width + 1, step):
        piece = rate[start : start + width]
        piece = piece[np.isfinite(piece)]
        if piece.size > width * MIN_VALID_FRACTION and _spread(piece) < LOW_VARIABILITY:
            low[start - first : start - first + width] = True
    runs = [(a, b) for a, b in _runs(low) if (b - a) / fs > PROLONGED_SECONDS]
    if not runs:
        return None
    start, end = max(runs, key=lambda run: run[1] - run[0])
    return fall.start + start / fs, fall.start + end / fs


def variability_alerts(rate: np.ndarray, line: np.ndarray, fs: float, falls: list[Fall]) -> list[dict[str, Any]]:
    spreads = minute_spreads(rate, line, fs)
    found = []
    for kind, limit, minutes in (
        ("variability_low", LOW_MINUTES, [k for k, v in enumerate(spreads) if v is not None and v < LOW_VARIABILITY]),
        ("variability_high", HIGH_MINUTES, [k for k, v in enumerate(spreads) if v is not None and v > HIGH_VARIABILITY]),
    ):
        if len(minutes) > limit:
            found.append(_alert(kind, 60 * minutes[0], 60 * (minutes[-1] + 1), minutes=len(minutes)))
    for fall in falls:
        if fall.seconds > PROLONGED_SECONDS and (part := _low_inside(rate, fs, fall)):
            found.append(_alert("variability_low_in_fall", *part))
    return found


def fall_alerts(falls: list[Fall]) -> list[dict[str, Any]]:
    return [
        _alert("fall_5" if fall.seconds > VERY_PROLONGED_SECONDS else "fall_3", fall.start, fall.end, lowest=round(fall.lowest))
        for fall in falls
        if fall.seconds > PROLONGED_SECONDS
    ]


def contraction_alerts(contractions: list[Contraction], checked: np.ndarray) -> list[dict[str, Any]]:
    """FIGO: more than 5 in 10 minutes, twice in a row or on average over 30 minutes.

    ``checked`` says for each second of the hour whether contractions can be counted there.
    """
    starts = np.array([c.start for c in contractions])

    def count(first: int, seconds: int) -> int:
        if not checked[first : first + seconds].all():
            return 0
        return int(np.sum((starts >= first) & (starts < first + seconds)))

    over = np.zeros(checked.size, dtype=bool)
    for first in range(0, checked.size - 1200 + 1, 60):
        if count(first, 600) > 5 and count(first + 600, 600) > 5:
            over[first : first + 1200] = True
    for first in range(0, checked.size - 1800 + 1, 60):
        if count(first, 1800) > 15:
            over[first : first + 1800] = True
    return [_alert("contractions", a, b, count=int(np.sum((starts >= a) & (starts < b)))) for a, b in _runs(over)]
