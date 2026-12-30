"""The protected baseline of versions 6 and 7: that of version 3, but held through a sudden long fall. docs/expert_versions.md says why.

Our own rules; needs only numpy, like the present code. The website does not use this file. Research only, not for clinical use.
"""

from __future__ import annotations

import numpy as np

from viewer import measure, next_reading

STEP = measure.GRID_SECONDS
DROP_BPM = 15.0  # FIGO: a fall is more than 15 bpm
BEFORE = 600 // STEP  # points of steady signal that give the earlier baseline
STAYS = 60 // STEP  # points after the drop that must be low as well
STEADY_BPM = 10.0  # middle half of a low stretch that can be a new baseline


def _back_for(near: np.ndarray, start: int, points: int) -> int:
    """The first point from ``start`` where the rate stays near the earlier baseline for ``points``. The size if there is none."""
    run = 0
    for k in range(start, near.size):
        run = run + 1 if near[k] else 0
        if run >= points:
            return k - points + 1
    return int(near.size)


def low_stretches(slow: np.ndarray, sudden: float, accept: float, near: float, part_way: float = 1.0) -> np.ndarray:
    """Points inside a sudden long fall, read from left to right. ``slow``: the rate every 10 seconds, NaN where it is not known.

    A stretch starts where the rate is 15 bpm below the earlier baseline and was near it at most ``sudden`` seconds before, and stays low for a minute. It lasts until the
    rate is back within ``near`` bpm for 30 seconds, or (version 7) has come back ``part_way`` from the lowest point so far to the earlier baseline. If it lasts ``accept`` seconds and is steady, it is a new baseline and not a fall.
    """
    held = np.zeros(slow.size, dtype=bool)
    used: list[float] = []  # the signal that counts as baseline so far
    k = 0
    while k < slow.size:
        value = slow[k]
        if not np.isfinite(value):
            k += 1
            continue
        if len(used) >= BEFORE // 5:
            earlier = float(np.median(used[-BEFORE:]))
            recent = slow[max(0, k - int(sudden) // STEP) : k]
            if value <= earlier - DROP_BPM and np.nanmedian(slow[k : k + STAYS]) <= earlier - DROP_BPM and np.nanmax(np.r_[recent, -np.inf]) >= earlier - near:
                back = slow >= earlier - near
                if part_way < 1:
                    lowest = np.fmin.accumulate(slow[k:])
                    back[k:] |= slow[k:] >= lowest + part_way * (earlier - lowest)
                end = _back_for(back, k, 3)
                part = slow[k:end]
                low, high = np.nanpercentile(part, [25, 75])
                if (end - k) * STEP >= accept and high - low <= STEADY_BPM:
                    used = [float(v) for v in part[np.isfinite(part)]]
                else:
                    held[k:end] = True
                k = end
                continue
        used.append(float(value))
        k += 1
    return held


def held_line(rate: np.ndarray, window: float, steady: float, trim: float, sudden: float, accept: float, near: float, part_way: float = 1.0) -> np.ndarray:
    """The baseline every 10 seconds. ``rate`` has one value per second."""
    points = np.arange(0, rate.size, STEP)
    slow = measure.moving_mean(rate, measure.SMOOTH_SECONDS)[points]
    held = low_stretches(slow, sudden, accept, near, part_way) | low_stretches(slow[::-1], sudden, accept, near, part_way)[::-1]
    rest = np.where(np.repeat(held, STEP)[: rate.size], np.nan, rate)
    if not np.isfinite(rest).any():
        return next_reading.median_line(rate, window, steady, trim)
    line = next_reading.median_line(rest, window, steady, trim)
    return np.round(np.interp(points, points[~held], line[~held]), 1) if held.any() else line
