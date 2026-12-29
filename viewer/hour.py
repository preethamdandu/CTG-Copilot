"""One hour of a recording: the readings table, the trace, the marks and the alerts.

The measurements are in viewer/measure.py and their rules in docs/display_rules.md. The model v7
does not use them.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ctg.features import ACCEL_DECEL_BPM, _runs, usable_uc_mask, variability_bpm
from ctg.preprocess import MIN_VALID_FRACTION, fill_short_gaps
from ctg.window import INPUTS4_MINUTES, INPUTS4_SHORT_MINUTES
from viewer import measure

HOUR = int(INPUTS4_MINUTES)
COLUMN = int(INPUTS4_SHORT_MINUTES)
SECONDS = HOUR * 60
SPANS = [(first, first + COLUMN * 60) for first in range(0, SECONDS, COLUMN * 60)]
DRAWN_SECONDS = 30
SECOND_STAGE_SECONDS = 60  # less heart rate than this is not offered as a trace
# The FIGO 2015 normal ranges, as in ctg/figo.py. A test compares the two.
NORMAL = {"baseline": (110.0, 160.0), "variability": (5.0, 25.0)}
COUNTS = {"accelerations": "acceleration", **{kind: kind for kind in measure.DECELERATIONS}}
NOT_VISIBLE = "not visible"
CANNOT_SEPARATE = "cannot separate contractions"


def normal_range(name: str, value: float | None) -> str | None:
    if value is None:
        return None
    low, high = NORMAL[name]
    return "outside, low" if value < low else "outside, high" if value > high else "inside"


def _series(values: np.ndarray, step: int = 1) -> list[float | None]:
    return [None if np.isnan(v) else round(float(v), 1) for v in values[::step]]


def _last_hour(values: np.ndarray, fs: float, end: int) -> np.ndarray:
    """The hour before ``end``. Minutes that were never recorded are NaN."""
    size = int(round(SECONDS * fs))
    part = np.asarray(values, dtype=float)[max(0, end - size) : end]
    return np.r_[np.full(size - part.size, np.nan), part]


def _mark(kind: str, start: float, end: float, **more: Any) -> dict[str, Any]:
    return {"start": int(start), "end": int(np.ceil(end)), "kind": kind, **more}


def _levels(away: np.ndarray, line: np.ndarray, fs: float) -> dict[str, Any]:
    """Baseline and variability of one column. ``away`` is the rate minus the baseline."""
    near = np.isfinite(away) & (np.abs(away) <= ACCEL_DECEL_BPM)
    if near.sum() / fs < measure.VISIBLE_SECONDS:
        return {"baseline": None, "variability": None, "baseline_note": NOT_VISIBLE}
    return {
        "baseline": round(float(np.median(line[np.isfinite(away)])), 1),
        "variability": round(variability_bpm(away, fs, baseline=0.0), 1),
        "baseline_note": None,
    }


def _spans(parts: list[tuple[int, int]]) -> list[dict[str, int]]:
    """Neighbouring parts joined."""
    joined: list[dict[str, int]] = []
    for start, end in parts:
        if joined and joined[-1]["end"] == start:
            joined[-1]["end"] = end
        else:
            joined.append({"start": start, "end": end})
    return joined


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    """Read the 60 minutes that end at sample ``end``. No later signal is used."""
    filled = fill_short_gaps(np.asarray(fhr, dtype=float)[:end], fs=fs)
    rate = _last_hour(filled, fs, end)
    uc_hour = np.full(rate.size, np.nan) if uc is None else _last_hour(uc, fs, end)
    usable = usable_uc_mask(uc_hour, fs)
    slow_rate = measure.per_second(rate, fs)

    grid = measure.baseline_line(slow_rate)
    points = np.arange(grid.size) * measure.GRID_SECONDS
    line = np.interp(np.arange(rate.size) / fs, points, grid)
    line_seconds = np.interp(np.arange(SECONDS), points, grid)

    step = int(round(fs))
    enough_rate = [float(np.isfinite(rate[a * step : b * step]).mean()) > MIN_VALID_FRACTION for a, b in SPANS]
    enough_uc = [float(usable[a * step : b * step].mean()) > MIN_VALID_FRACTION for a, b in SPANS]
    uc_seconds = measure.per_second(np.where(usable, uc_hour, np.nan), fs)
    contractions, separable = measure.find_contractions(uc_seconds, SPANS)

    def column_of(seconds: float) -> int:
        return min(int(seconds // SPANS[0][1]), len(SPANS) - 1)

    contractions = [c for c in contractions if separable[column_of(c.start)]]
    falls = measure.find_falls(rate, line, fs)
    marks = [
        *(_mark(measure.fall_kind(f, contractions, separable[column_of(f.start)]), f.start, f.end) for f in falls),
        *(_mark("acceleration", a, b) for a, b in measure.find_accelerations(rate, line, fs)),
        *(_mark("contraction", c.start, c.end, **({"check": True} if c.too_long else {})) for c in contractions),
    ]
    marks.sort(key=lambda mark: (mark["start"], mark["end"], mark["kind"]))

    def counts(first: int, last: int, assessed: bool) -> dict[str, int | None]:
        starts = {field: sum(m["kind"] == kind and first <= m["start"] < last for m in marks) for field, kind in COUNTS.items()}
        return {field: number if assessed else None for field, number in starts.items()}

    def contraction_count(first: int, last: int) -> int:
        return sum(m["kind"] == "contraction" and first <= m["start"] < last for m in marks)

    columns = []
    away = rate - line
    for k, (first, last) in enumerate(SPANS):
        part = slice(first * step, last * step)
        levels: dict[str, Any] = {"baseline": None, "variability": None, "baseline_note": None}
        if enough_rate[k]:
            levels = _levels(away[part], line[part], fs)
        columns.append(
            {
                "from": first // 60 - HOUR,
                "to": last // 60 - HOUR,
                "missing": round(100 * (1 - float(np.isfinite(rate[part]).mean())), 1),
                **counts(first, last, enough_rate[k]),
                "contractions": contraction_count(first, last) if enough_uc[k] and separable[k] else None,
                "contractions_note": CANNOT_SEPARATE if enough_uc[k] and not separable[k] else None,
                **levels,
                **{f"{name}_range": normal_range(name, levels[name]) for name in NORMAL},
            }
        )

    whole = float(np.isfinite(rate).mean())
    levels = _levels(away, line, fs) if whole > MIN_VALID_FRACTION else {"baseline": None, "variability": None, "baseline_note": None}
    seen = [column["baseline"] for column in columns if column["baseline"] is not None]
    low, high = (min(seen), max(seen)) if seen and levels["baseline"] is not None else (None, None)
    ranges = {normal_range("baseline", low), normal_range("baseline", high)} - {"inside"}
    not_separable = any(uc_here and not apart for uc_here, apart in zip(enough_uc, separable, strict=True))
    enough_contractions = float(usable.mean()) > MIN_VALID_FRACTION
    hour = {
        "from": -HOUR,
        "to": 0,
        "missing": round(100 * (1 - whole), 1),
        **counts(0, SECONDS, whole > MIN_VALID_FRACTION),
        "contractions": contraction_count(0, SECONDS) if enough_contractions and not not_separable else None,
        "contractions_note": CANNOT_SEPARATE if enough_contractions and not_separable else None,
        **levels,
        "baseline_low": low,
        "baseline_high": high,
        "baseline_range": "outside, low and high" if len(ranges) == 2 else ranges.pop() if ranges else normal_range("baseline", low),
        "variability_range": normal_range("variability", levels["variability"]),
    }

    counted = np.repeat([a and b for a, b in zip(enough_uc, separable, strict=True)], SPANS[0][1])
    still_low = measure.unrecovered(rate, line, fs, falls)
    alerts = [
        *measure.rate_alerts(slow_rate, line_seconds),
        *measure.fall_alerts(falls, still_low),
        *measure.close_falls(falls, SECONDS, still_low),
        *measure.repeated_falls(slow_rate, falls, contractions, counted),
        *measure.variability_alerts(rate, line, fs, falls),
        *measure.contraction_alerts(contractions, counted),
        *({"kind": "missing", **part} for part in _spans([s for s, enough in zip(SPANS, enough_rate, strict=True) if not enough])),
    ]
    alerts = measure.in_order(alerts)
    not_checked: list[dict[str, Any]] = []
    uncounted = _spans([s for k, s in enumerate(SPANS) if not (enough_uc[k] and separable[k])])
    if uncounted:
        not_checked.append({"check": "contractions", "parts": uncounted})
    measured = sum(spread is not None for spread in measure.minute_spreads(rate, line, fs))
    if measured <= measure.LOW_MINUTES:
        not_checked.append({"check": "variability", "minutes": measured})

    # The line is not drawn where there is no signal within 30 seconds.
    seconds = np.flatnonzero(np.isfinite(slow_rate))
    after = np.searchsorted(seconds, points)
    gap = np.minimum(np.abs(seconds[np.minimum(after, seconds.size - 1)] - points), np.abs(seconds[np.maximum(after - 1, 0)] - points))
    drawn = np.where(gap <= DRAWN_SECONDS, grid, np.nan)
    return {
        "columns": columns,
        "hour": hour,
        "marks": marks,
        "alerts": alerts,
        "alert_groups": measure.group_alerts(alerts),
        "falls_in_30": measure.falls_in_30(falls, slow_rate, counted, SPANS, enough_rate),
        "not_checked": not_checked,
        "trace": {
            "fhr": _series(rate, step),
            "uc": _series(uc_hour, step),
            "baseline": _series(drawn),
            "uc_unusable": [_part(a, b, fs) for a, b in _runs(~usable)],
            "uc_not_separable": _spans([s for k, s in enumerate(SPANS) if enough_uc[k] and not separable[k]]),
        },
    }


def _part(start: int, end: int, fs: float) -> dict[str, int]:
    return {"start": int(start / fs), "end": int(np.ceil(end / fs))}


def signal_share(fhr: np.ndarray, fs: float, end: int) -> float:
    """Share of the hour before ``end`` that has a heart rate, after short gaps are bridged."""
    return float(np.isfinite(_last_hour(fill_short_gaps(np.asarray(fhr, dtype=float)[:end], fs=fs), fs, end)).mean())


def second_stage(fhr: np.ndarray, uc: np.ndarray | None, fs: float, start: int) -> dict[str, Any] | None:
    """The signal after the start of the second stage, as a trace without any reading."""
    rate = np.asarray(fhr, dtype=float)[start:]
    if rate.size == 0:
        return None
    rate = fill_short_gaps(rate, fs=fs)
    if np.isfinite(rate).sum() / fs < SECOND_STAGE_SECONDS:
        return None
    step = int(round(fs))
    pressure = np.full(rate.size, np.nan) if uc is None else np.asarray(uc, dtype=float)[start:]
    return {"fhr": _series(rate, step), "uc": _series(pressure, step)}


def read_recording(fhr: np.ndarray, uc: np.ndarray | None, fs: float, stage_two: int | None) -> dict[str, Any]:
    """The hour before the second stage or, if the file does not mark it, the last hour."""
    end = stage_two or int(np.asarray(fhr).size)
    return {
        **read_hour(fhr, uc, fs, end),
        "ends": "the first stage" if stage_two else "the recording",
        "second_stage": second_stage(fhr, uc, fs, end) if stage_two else None,
    }


def filters(data: dict[str, Any]) -> list[str]:
    """The filters of the recordings list that this hour belongs to."""
    kinds = {alert["kind"] for alert in data["alerts"]}
    found = {
        "fast": "fast" in kinds,
        "low_variability": any(column["variability_range"] == "outside, low" for column in data["columns"]),
        "prolonged": bool(kinds & {"fall_3", "fall_5"}),
        "missing": "missing" in kinds,
        "none": not data["alert_groups"]["heart"] and not data["alert_groups"]["limit"],
    }
    return [name for name, yes in found.items() if yes]
