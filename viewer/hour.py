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
VARIABILITY_SECONDS = 60  # fewer seconds of baseline than this give no variability
SECOND_STAGE_SECONDS = 60  # less heart rate than this is not offered as a trace
# The FIGO 2015 normal ranges, as in ctg/figo.py. A test compares the two.
NORMAL = {"baseline": (110.0, 160.0), "variability": (5.0, 25.0)}
COUNTS = {
    "accelerations": lambda m: m["kind"] == "acceleration",
    "decelerations": lambda m: m["kind"] == "fall",
    "prolonged": lambda m: m["kind"] == "fall" and m["seconds"] > measure.PROLONGED_SECONDS,
    "near_gap": lambda m: m["kind"] == "fall" and "near_gap" in m,
    "shallow": lambda m: m["kind"] == "shallow",
}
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


def _variability(quiet: np.ndarray, fs: float) -> float | None:
    """``quiet`` is the rate minus the baseline, with NaN inside falls and accelerations."""
    if np.isfinite(quiet).sum() / fs < VARIABILITY_SECONDS:
        return None
    value = variability_bpm(quiet, fs, baseline=0.0)
    return round(value, 1) if np.isfinite(value) else None


def _levels(away: np.ndarray, quiet: np.ndarray, line: np.ndarray, fs: float) -> dict[str, Any]:
    """Baseline and variability of one column. ``away`` is the rate minus the baseline."""
    near = np.isfinite(away) & (np.abs(away) <= ACCEL_DECEL_BPM)
    if near.sum() / fs < measure.VISIBLE_SECONDS:
        return {"baseline": None, "variability": None, "baseline_note": NOT_VISIBLE}
    return {
        "baseline": round(float(np.median(line[np.isfinite(away)])), 1),
        "variability": _variability(quiet, fs),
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
    return read_so_far(fhr, uc, fs, end, HOUR)


def read_so_far(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int, minutes: int) -> dict[str, Any]:
    """The same hour after its first ``minutes``. Later signal is cut off before anything is measured."""
    step = int(round(fs))
    now = 60 * minutes  # seconds of the hour that have been seen
    cut = max(0, end - (SECONDS - now) * step)
    rate = _last_hour(np.r_[fill_short_gaps(np.asarray(fhr, dtype=float)[:cut], fs=fs), np.full(end - cut, np.nan)], fs, end)
    uc_hour = np.full(rate.size, np.nan)
    if uc is not None:
        uc_hour = _last_hour(np.r_[np.asarray(uc, dtype=float)[:cut], np.full(end - cut, np.nan)], fs, end)
    usable = usable_uc_mask(uc_hour, fs)
    slow_rate = measure.per_second(rate, fs)
    over = [last <= now for _first, last in SPANS]  # columns whose 10 minutes are over

    points = np.arange(0, now, measure.GRID_SECONDS)
    empty = minutes < HOUR and not np.isfinite(slow_rate).any()
    grid = np.full(points.size, np.nan) if empty else measure.baseline_line(slow_rate[:now])
    line = np.interp(np.arange(rate.size) / fs, points, grid)
    line_seconds = np.interp(np.arange(SECONDS), points, grid)

    enough_rate = [ok and float(np.isfinite(rate[a * step : b * step]).mean()) > MIN_VALID_FRACTION for ok, (a, b) in zip(over, SPANS, strict=True)]
    enough_uc = [ok and float(usable[a * step : b * step].mean()) > MIN_VALID_FRACTION for ok, (a, b) in zip(over, SPANS, strict=True)]
    uc_seconds = measure.per_second(np.where(usable, uc_hour, np.nan), fs)
    contractions, separable = measure.find_contractions(uc_seconds[:now], SPANS)

    def column_of(seconds: float) -> int:
        return min(int(seconds // SPANS[0][1]), len(SPANS) - 1)

    contractions = [c for c in contractions if separable[column_of(c.start)]]
    falls = measure.find_falls(rate[: now * step], line[: now * step], fs)
    accelerations = measure.find_accelerations(rate, line, fs)
    away = rate - line
    quiet = measure.leave_out(away, fs, [*((f.start, f.end) for f in falls), *accelerations])
    shallow = []
    if not accelerations and (some := measure.find_shallow(rate[: now * step], line[: now * step], fs, falls)):
        rest = measure.leave_out(quiet, fs, [(f.start, f.end) for f in some])
        values = [_levels(away[part], rest[part], line[part], fs)["variability"] if ok else None for part, ok in zip((slice(a * step, b * step) for a, b in SPANS), enough_rate, strict=True)]
        shallow = [f for f in some if (value := values[column_of(f.start)]) is not None and value < measure.LOW_VARIABILITY]
        quiet = measure.leave_out(quiet, fs, [(f.start, f.end) for f in shallow])
    near_gap = [f for f in [*falls, *shallow] if measure.touches_gap(rate[: now * step], fs, f)]

    def fall_mark(fall: measure.Fall, kind: str = "fall") -> dict[str, Any]:
        facts = {
            "seconds": measure.shown_seconds(fall.seconds),
            "lowest": round(fall.lowest),
            "depth": round(float(line[int(round(fall.low * fs))]) - fall.lowest),
            "lag": measure.fall_lag(fall, contractions, separable[column_of(fall.start)]),
        }
        return _mark(kind, fall.start, fall.end, **facts, **({"near_gap": True} if fall in near_gap else {}))

    marks = [
        *(fall_mark(f) for f in falls),
        *(fall_mark(f, "shallow") for f in shallow),
        *(_mark("acceleration", a, b) for a, b in accelerations),
        *(_mark("contraction", c.start, c.end, **({"check": True} if c.too_long else {})) for c in contractions),
    ]
    marks.sort(key=lambda mark: (mark["start"], mark["end"], mark["kind"]))

    def counts(first: int, last: int, assessed: bool) -> dict[str, int | None]:
        starts = {field: sum(first <= m["start"] < last and counted(m) for m in marks) for field, counted in COUNTS.items()}
        return {field: number if assessed else None for field, number in starts.items()}

    def contraction_count(first: int, last: int) -> int:
        return sum(m["kind"] == "contraction" and first <= m["start"] < last for m in marks)

    columns = []
    for k, (first, last) in enumerate(SPANS):
        part = slice(first * step, last * step)
        levels: dict[str, Any] = {"baseline": None, "variability": None, "baseline_note": None}
        if enough_rate[k]:
            levels = _levels(away[part], quiet[part], line[part], fs)
        columns.append(
            {
                "from": first // 60 - HOUR,
                "to": last // 60 - HOUR,
                "missing": round(100 * (1 - float(np.isfinite(rate[part]).mean())), 1) if over[k] else None,
                **({} if over[k] else {"waiting": True}),
                **counts(first, last, enough_rate[k]),
                "contractions": contraction_count(first, last) if enough_uc[k] and separable[k] else None,
                "contractions_note": CANNOT_SEPARATE if enough_uc[k] and not separable[k] else None,
                **levels,
                **{f"{name}_range": normal_range(name, levels[name]) for name in NORMAL},
            }
        )

    seen_rate, seen_line = rate[: now * step], line[: now * step]
    whole = float(np.isfinite(seen_rate).mean())
    levels = _levels(away, quiet, line, fs) if whole > MIN_VALID_FRACTION else {"baseline": None, "variability": None, "baseline_note": None}
    seen = [column["baseline"] for column in columns if column["baseline"] is not None]
    low, high = (min(seen), max(seen)) if seen and levels["baseline"] is not None else (None, None)
    ranges = {normal_range("baseline", low), normal_range("baseline", high)} - {"inside"}
    not_separable = any(uc_here and not apart for uc_here, apart in zip(enough_uc, separable, strict=True))
    enough_contractions = float(usable[: now * step].mean()) > MIN_VALID_FRACTION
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
    still_low = measure.unrecovered(seen_rate, seen_line, fs, falls)
    seen_minutes = np.isfinite(rate.reshape(HOUR, -1)).mean(axis=1) >= measure.MINUTE_SIGNAL
    alerts = [
        *measure.rate_alerts(slow_rate[:now], line_seconds[:now]),
        *measure.fall_alerts(falls, still_low, near_gap, measure.rate_now(seen_rate, fs, falls) if minutes < HOUR else None),
        *measure.close_falls(falls, now, still_low, near_gap),
        *measure.repeated_falls(slow_rate, falls, contractions, counted),
        *measure.low_alerts(measure.minute_spreads(quiet, np.zeros(quiet.size), fs), seen_minutes, [c["variability"] for c in columns], shallow, now),
        *measure.variability_alerts(rate, line, fs, falls),
        *measure.contraction_alerts(contractions, counted),
        *({"kind": "missing", **part} for part in _spans([s for s, enough in zip(SPANS[: sum(over)], enough_rate, strict=False) if not enough])),
    ]
    alerts = measure.in_order(alerts)
    not_checked: list[dict[str, Any]] = []
    if missing := [s for k, s in enumerate(SPANS) if over[k] and not enough_rate[k]]:
        not_checked.append({"check": "rate", "parts": _spans(missing)})
    if unjudged := [s for k, s in enumerate(SPANS) if over[k] and columns[k]["variability"] is None]:
        not_checked.append({"check": "variability", "parts": _spans(unjudged)})
    uncounted = _spans([s for k, s in enumerate(SPANS) if over[k] and not (enough_uc[k] and separable[k])])
    if uncounted:
        not_checked.append({"check": "contractions", "parts": uncounted})

    # The line is not drawn where there is no signal within 30 seconds.
    seconds = np.r_[-np.inf, np.flatnonzero(np.isfinite(slow_rate)), np.inf]
    after = np.searchsorted(seconds, points)
    gap = np.minimum(seconds[after] - points, points - seconds[after - 1])
    drawn = np.r_[np.where(gap <= DRAWN_SECONDS, grid, np.nan), np.full(SECONDS // measure.GRID_SECONDS - points.size, np.nan)]
    return {
        "columns": columns,
        "hour": hour,
        "marks": marks,
        "alerts": alerts,
        "alert_groups": measure.group_alerts(alerts),
        "falls_in_30": measure.falls_in_30(falls, slow_rate, counted, SPANS, enough_rate, now),
        "not_checked": not_checked,
        "trace": {
            "fhr": _series(rate, step),
            "uc": _series(uc_hour, step),
            "baseline": _series(drawn),
            "uc_unusable": [_part(a, b, fs) for a, b in _runs(~usable[: now * step])],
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
