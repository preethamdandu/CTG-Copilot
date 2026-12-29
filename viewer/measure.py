"""Display measurements of the website: baseline, falls, contractions and alerts.

The rules, with their sources, are in docs/display_rules.md. They were written before they were run
on a recording. The model v7 does not use them. This module also runs in Pyodide, so it needs only
numpy and ctg/. Times are in seconds of the hour. Research only, not for clinical use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ctg.features import ACCEL_DECEL_BPM, MIN_EVENT_SECONDS, _runs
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
JUMP_BPM = 25.0  # between two neighbouring samples
JUMP_SECONDS = 15
CURVE_SECONDS, LOWEST_SECONDS = 3, 1  # moving medians
EDGE_SECONDS = 60  # how far the start and end of a fall are searched for
PROLONGED_SECONDS = 180  # FIGO
VERY_PROLONGED_SECONDS = 300  # FIGO
AFTER_CONTRACTION_SECONDS = 30

SMOOTH_SECONDS = 15
TONE_SECONDS = 240
CONTRACTION_LINE = 0.30
CONTRACTION_UNITS = 5.0
VALLEY = 0.5
CONTRACTION_SECONDS = 30
MAX_CONTRACTION_SECONDS = 120  # FIGO

NEAR_LIMIT_SECONDS = 150
BRIDGED_SECONDS = 15  # as ctg.preprocess: shorter gaps are bridged
REPEATED_SECONDS = 1800  # FIGO: late or prolonged ones during more than 30 minutes
REPEATED_COUNT = 3
ALERT_ORDER = (
    ("fall_5", "fall_3"),
    ("slow",),
    ("fast",),
    ("close",),
    ("fall_near",),
    ("fall_open",),
    ("repeated",),
    ("variability_low_in_fall", "variability_low", "variability_30"),
    ("variability_columns",),
    ("variability_high",),
    ("contractions",),
    ("missing",),
)

SLOW_BPM, FAST_BPM = 100.0, 160.0
RATE_SECONDS = 600
LOW_VARIABILITY, HIGH_VARIABILITY = 5.0, 25.0
LOW_MINUTES, HIGH_MINUTES = 50, 30
NICE_LOW_MINUTES = 30  # NICE NG229, amber: 30 to 50 minutes
LOW_SHARE, JUDGED_SHARE = 5 / 6, 1 / 2
SHOULDER_SECONDS = 10  # beside a fall or acceleration, not judged as baseline
SHALLOW_BPM = 10.0  # FIGO 4.1.4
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
    low: float  # lowest point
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


def _outside(rate: np.ndarray, line: np.ndarray, fs: float, side: int, bpm: float = ACCEL_DECEL_BPM) -> list[tuple[int, int]]:
    """Runs of 15 bpm (``bpm``) or more below (-1) or above (1) the baseline.

    Where the baseline steps to a new level, the slope of the rate is no fall and no rise. So a run
    that touches the step must be outside both levels.
    """
    known = np.isfinite(rate)
    outside = known & (side * (rate - line) >= bpm)
    grid = int(round(GRID_SECONDS * fs))
    points = np.r_[line[::grid], line[-1]]
    for k in np.flatnonzero(np.abs(np.diff(points)) > STEP_BPM):
        first, last = max(0, (int(k) - 1) * grid), min(rate.size, (int(k) + 2) * grid)
        both = side * max(side * points[k], side * points[k + 1])
        for start, end in _runs(outside):
            if start < last and end > first:
                outside[start:end] &= side * (rate[start:end] - both) >= bpm
    return _runs(outside)


def without_jumps(rate: np.ndarray, fs: float) -> np.ndarray:
    """Bridge short stretches that begin and end with a jump of the signal, in opposite directions."""
    rate = rate.copy()
    steps = np.diff(rate)
    jumps = np.flatnonzero(np.abs(steps) > JUMP_BPM)  # a missing sample gives no jump
    done = -1
    for k, first in enumerate(jumps):
        if first <= done:
            continue
        for last in jumps[k + 1 :]:
            if (last - first) / fs >= JUMP_SECONDS or not np.isfinite(rate[first : last + 2]).all():
                break
            if steps[first] * steps[last] < 0:
                rate[first + 1 : last + 1] = np.interp(np.arange(first + 1, last + 1), [first, last + 1], [rate[first], rate[last + 1]])
                done = last
                break
    return rate


def moving_median(rate: np.ndarray, fs: float, seconds: float) -> np.ndarray:
    """Centred, over the finite samples. NaN stays NaN."""
    windows = np.sort(_windows(rate, 2 * int(round(seconds * fs / 2)) + 1), axis=1)  # NaN goes last
    count = np.isfinite(windows).sum(axis=1)
    row = np.arange(rate.size)
    middle = (windows[row, np.maximum(count - 1, 0) // 2] + windows[row, count // 2]) / 2
    return np.where(np.isfinite(rate), middle, np.nan)


def _edge(away: np.ndarray, fs: float, start: int, step: int) -> int:
    """Samples from ``start``, in the direction of ``step``, until the curve is back near the baseline."""
    part = away[start::step][: int(round(EDGE_SECONDS * fs))]
    missing = np.flatnonzero(~np.isfinite(part))
    stopped = bool(missing.size) or part.size < int(round(EDGE_SECONDS * fs))
    part = part[: missing[0]] if missing.size else part
    back = np.flatnonzero(part >= -RETURN_BPM)
    if back.size:
        return int(back[0])
    return part.size if stopped else int(np.argmax(part)) + 1


def find_falls(rate: np.ndarray, line: np.ndarray, fs: float, bpm: float = ACCEL_DECEL_BPM) -> list[Fall]:
    """Falls from leaving the baseline to the return. ``rate`` ends where the signal seen ends."""
    smooth = without_jumps(rate, fs)
    curve = moving_median(smooth, fs, CURVE_SECONDS)
    lowest = np.fmin(moving_median(smooth, fs, LOWEST_SECONDS), curve)
    away = curve - line
    groups: list[list[int]] = []  # start, end, and the end at the 15 bpm line
    for first, last in _outside(curve, line, fs, -1, bpm):
        start = first - _edge(away, fs, first - 1, -1) if first else 0
        end = last + _edge(away, fs, last, 1)
        if groups:
            before = groups[-1]
            close = (first - before[2]) / fs < MAX_JOIN_SECONDS and not _returned(rate, line, fs, before[2], first)
            if close or start < before[1]:
                before[1:] = [max(before[1], end), last]
                continue
        groups.append([start, end, last])
    falls = []
    for start, end, _last in groups:
        if (end - start) / fs >= MIN_EVENT_SECONDS:
            low = start + int(np.nanargmin(lowest[start:end]))
            falls.append(Fall(start / fs, end / fs, low / fs, float(lowest[low])))
    return falls


def find_shallow(rate: np.ndarray, line: np.ndarray, fs: float, falls: list[Fall]) -> list[Fall]:
    """Falls of 10 to 15 bpm that overlap none of ``falls``. Whether they are shown depends on the variability."""
    return [
        some
        for some in find_falls(rate, line, fs, SHALLOW_BPM)
        if line[int(round(some.low * fs))] - some.lowest < ACCEL_DECEL_BPM and not any(f.start < some.end and f.end > some.start for f in falls)
    ]


def leave_out(away: np.ndarray, fs: float, parts: list[tuple[float, float]]) -> np.ndarray:
    """NaN inside the parts, so that only baseline segments remain."""
    rest = away.copy()
    for start, end in parts:
        rest[max(0, int(round((start - SHOULDER_SECONDS) * fs))) : int(round((end + SHOULDER_SECONDS) * fs))] = np.nan
    return rest


def low_stretch(spreads: list[float | None], seen: np.ndarray) -> tuple[int, int, int] | None:
    """The longest stretch of low variability: first minute, minute after the last, minutes with heart rate."""
    signal = np.r_[0, np.cumsum(seen)]
    judged = np.r_[0, np.cumsum([v is not None for v in spreads])]
    low = [v is not None and v < LOW_VARIABILITY for v in spreads]
    counted = np.r_[0, np.cumsum(low)]
    minutes = np.flatnonzero(low)
    found = [
        (int(a), int(b) + 1, int(signal[b + 1] - signal[a]))
        for a in minutes
        for b in minutes[minutes >= a]
        if judged[b + 1] - judged[a] >= JUDGED_SHARE * (b + 1 - a) and counted[b + 1] - counted[a] >= LOW_SHARE * (judged[b + 1] - judged[a])
    ]
    return max(found, key=lambda part: part[2]) if found else None


def low_alerts(spreads: list[float | None], seen: np.ndarray, columns: list[float | None], shallow: list[Fall], now: int) -> list[dict[str, Any]]:
    """Low variability in the baseline segments. ``columns`` has the variability of each column."""
    def alert(kind: str, start: int, end: int, **more: int) -> dict[str, Any]:
        inside = sum(start <= fall.start < end for fall in shallow)
        return _alert(kind, start, end, **more, **({"shallow": inside} if inside else {}))

    found = []
    part = low_stretch(spreads, seen)
    if part and part[2] >= NICE_LOW_MINUTES:
        found.append(alert("variability_low" if part[2] > LOW_MINUTES else "variability_30", 60 * part[0], 60 * part[1], minutes=part[2]))
        if part[2] > LOW_MINUTES:
            return found
    known = {k: value for k, value in enumerate(columns) if value is not None}
    if now >= REPEATED_SECONDS and known and max(known.values()) < LOW_VARIABILITY:
        found.append(alert("variability_columns", LEVEL_SECONDS * min(known), LEVEL_SECONDS * (max(known) + 1), count=len(known)))
    return found


def find_accelerations(rate: np.ndarray, line: np.ndarray, fs: float) -> list[tuple[float, float]]:
    runs = _outside(rate, line, fs, 1)
    return [(a / fs, b / fs) for a, b in runs if MIN_EVENT_SECONDS <= (b - a) / fs < LEVEL_SECONDS]


def shown_seconds(seconds: float) -> int:
    """Rounded so that the length shown is on the same side of the 3-minute limit as the fall."""
    return int(seconds) if NEAR_LIMIT_SECONDS <= seconds <= PROLONGED_SECONDS else int(np.ceil(seconds))


def fall_lag(fall: Fall, contractions: list[Contraction], separable: bool) -> int | None:
    """Seconds from the peak of the fall's contraction to its lowest point. None: timing not clear."""
    near = [c for c in contractions if _near(c, fall)]
    if not separable or not near:
        return None
    own = min(near, key=lambda c: abs(c.peak - fall.low))
    return None if own.too_long else round(fall.low - own.peak)


def touches_gap(rate: np.ndarray, fs: float, fall: Fall) -> bool:
    """Whether signal is missing inside the fall or directly beside it. ``rate`` ends where the signal seen ends."""
    first, last = int(round(fall.start * fs)), int(round(fall.end * fs))
    return not np.isfinite(rate[max(0, first - 1) : last + 1]).all()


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


PATTERNS = ("repeated", "contractions", "variability_low", "variability_30", "variability_columns", "variability_high")


def group_alerts(alerts: list[dict[str, Any]]) -> dict[str, list[Any]]:
    """Positions in ``alerts``: one main line for the same minutes, with the others as its details."""
    groups: dict[str, list[Any]] = {"now": [], "heart": [], "limit": [], "signal": []}
    lines: list[dict[str, Any]] = []
    for k, alert in enumerate(alerts):
        if alert["kind"] == "missing":
            groups["signal"].append(k)
            continue
        if "now" in alert:
            groups["now"].append(k)
            continue
        for line in [] if alert["kind"] in PATTERNS else lines:
            main = alerts[line["main"]]
            shared = min(alert["end"], main["end"]) - max(alert["start"], main["start"])
            shorter = min(alert["end"] - alert["start"], main["end"] - main["start"])
            if main["kind"] not in PATTERNS and 2 * shared >= shorter:
                line["details"].append(k)
                break
        else:
            line = {"main": k, "details": []}
            lines.append(line)
            groups["limit" if alert["kind"] == "fall_near" and alert.get("unrecovered") != "end" else "heart"].append(line)
    return groups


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
    minutes = [k for k, v in enumerate(spreads) if v is not None and v > HIGH_VARIABILITY]
    if len(minutes) > HIGH_MINUTES:
        found.append(_alert("variability_high", 60 * minutes[0], 60 * (minutes[-1] + 1), minutes=len(minutes)))
    for fall in falls:
        if fall.seconds > PROLONGED_SECONDS and (part := _low_inside(rate, fs, fall)):
            found.append(_alert("variability_low_in_fall", *part))
    return found


def unrecovered(rate: np.ndarray, line: np.ndarray, fs: float, falls: list[Fall]) -> str | None:
    """Whether the last fall has not come back at the "end" of the signal seen, or when the "signal" stops."""
    if not falls:
        return None
    end, last = int(round(falls[-1].end * fs)), int(np.flatnonzero(np.isfinite(rate))[-1]) + 1
    after = (rate - line)[end:last]
    if (last - end) / fs >= MAX_JOIN_SECONDS or (after.size and np.nanmean(after) >= -RETURN_BPM):
        return None
    return "end" if (rate.size - last) / fs < BRIDGED_SECONDS else "signal"


def rate_now(rate: np.ndarray, fs: float, falls: list[Fall]) -> int | None:
    """The present rate when the last fall is still going on. ``rate`` ends where the signal seen ends."""
    seen = np.flatnonzero(np.isfinite(rate))
    if not falls or not seen.size or (rate.size - seen[-1] - 1) / fs >= BRIDGED_SECONDS or round(falls[-1].end * fs) <= seen[-1]:
        return None
    last = int(seen[-1]) + 1
    return round(float(np.nanmedian(rate[max(0, last - int(round(fs))) : last])))


def fall_alerts(falls: list[Fall], still_low: str | None, near_gap: list[Fall], now: int | None = None) -> list[dict[str, Any]]:
    """Long falls, falls just under the limit, and a shorter last fall that has not recovered."""
    found = []
    for fall in falls:
        more: dict[str, Any] = {"unrecovered": still_low} if still_low and fall is falls[-1] else {}
        if fall.seconds > PROLONGED_SECONDS:
            kind = "fall_5" if fall.seconds > VERY_PROLONGED_SECONDS else "fall_3"
        elif fall.seconds >= NEAR_LIMIT_SECONDS:
            kind = "fall_near"
        elif more:
            kind = "fall_open"
        else:
            continue
        if fall in near_gap:
            more["near_gap"] = True
        if now is not None and fall is falls[-1]:
            more["now"] = now
        found.append(_alert(kind, fall.start, fall.end, seconds=shown_seconds(fall.seconds), lowest=round(fall.lowest), **more))
    return found


def close_falls(falls: list[Fall], seconds: int, still_low: str | None, near_gap: list[Fall]) -> list[dict[str, Any]]:
    """Two or more falls that take up more than half of any 10 minutes."""
    groups: list[list[int]] = []
    for first in range(0, seconds - RATE_SECONDS + 1):
        last = first + RATE_SECONDS
        here = [k for k, fall in enumerate(falls) if fall.start < last and fall.end > first]
        low = sum(min(falls[k].end, last) - max(falls[k].start, first) for k in here)
        if len(here) < 2 or low <= RATE_SECONDS / 2:
            continue
        if groups and here[0] <= groups[-1][-1]:
            groups[-1] = list(range(groups[-1][0], max(groups[-1][-1], here[-1]) + 1))
        else:
            groups.append(here)
    found = []
    for group in groups:
        part = [falls[k] for k in group]
        more: dict[str, Any] = {"unrecovered": still_low} if still_low and part[-1] is falls[-1] else {}
        if any(fall in near_gap for fall in part):
            more["near_gap"] = True
        total, lowest = round(sum(fall.seconds for fall in part)), round(min(fall.lowest for fall in part))
        found.append(_alert("close", part[0].start, part[-1].end, count=len(part), seconds=total, lowest=lowest, **more))
    return found


def _near(contraction: Contraction, fall: Fall) -> bool:
    """The fall overlaps the contraction or starts soon after it."""
    return contraction.start < fall.end and contraction.end + AFTER_CONTRACTION_SECONDS >= fall.start


def repeated_falls(rate: np.ndarray, falls: list[Fall], contractions: list[Contraction], checked: np.ndarray) -> list[dict[str, Any]]:
    """FIGO: falls are repetitive with more than half of the contractions.

    ``rate`` and ``checked`` have one value per second. Gives the longest stretch, if there is one.
    """
    judged = []
    for c in contractions:
        if np.isfinite(rate[int(c.start) : int(c.end) + AFTER_CONTRACTION_SECONDS]).mean() >= MIN_VALID_FRACTION:
            judged.append((c.start, {k for k, fall in enumerate(falls) if _near(c, fall)}))
    best: tuple[tuple[float, float], dict[str, Any]] | None = None
    for first in range(0, checked.size - REPEATED_SECONDS + 1, 60):
        for last in range(first + REPEATED_SECONDS, checked.size + 1, 60):
            if not checked[first:last].all():
                break
            here = [with_falls for start, with_falls in judged if first <= start < last]
            count = sum(bool(with_falls) for with_falls in here)
            if len(here) < REPEATED_COUNT or 2 * count <= len(here) or len(set().union(*here)) < REPEATED_COUNT:
                continue
            rank = (last - first, count / len(here))
            if best is None or rank > best[0]:
                best = rank, _alert("repeated", first, last, count=count, contractions=len(here))
    return [best[1]] if best else []


def falls_in_30(falls: list[Fall], rate: np.ndarray, checked: np.ndarray, columns: list[tuple[int, int]], enough: list[bool], now: int) -> list[dict[str, int]]:
    """The number of falls in each half of the hour where contractions cannot be judged. No alert."""
    parts = []
    for first in range(0, now - REPEATED_SECONDS + 1, REPEATED_SECONDS):
        last = first + REPEATED_SECONDS
        assessed = any(ok for (a, _b), ok in zip(columns, enough, strict=True) if first <= a < last)
        if assessed and not checked[first:last].all():
            missing = round(float((~np.isfinite(rate[first:last])).sum()) / 60)
            parts.append({"start": first, "end": last, "falls": sum(first <= f.start < last for f in falls), "missing_minutes": missing})
    return parts


def in_order(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Heart rate first, with the longest and deepest falls at the top. Missing signal last."""
    def key(alert: dict[str, Any]) -> tuple[float, ...]:
        length = alert.get("seconds", alert["end"] - alert["start"])
        return next(k for k, kinds in enumerate(ALERT_ORDER) if alert["kind"] in kinds), -length, alert.get("lowest", 0), alert["start"]

    return sorted(alerts, key=key)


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
