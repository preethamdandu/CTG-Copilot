"""One hour of a recording: the readings table, the trace and the marks. All rules come from ctg/."""

from __future__ import annotations

from math import ceil
from typing import Any

import numpy as np

from ctg.features import (
    ACCEL_DECEL_BPM,
    MIN_EVENT_SECONDS,
    _runs,
    contractions_on_usable_uc,
    count_accelerations,
    usable_uc_mask,
    variability_bpm,
)
from ctg.inputs5 import LOCAL_BASELINE_STEP_SECONDS, Inputs5Window, analysis_window, short_window_fields
from ctg.preprocess import MIN_VALID_FRACTION
from ctg.window import INPUTS4_MINUTES, INPUTS4_PROLONGED_SECONDS, INPUTS4_SHORT_MINUTES

HOUR = int(INPUTS4_MINUTES)
COLUMN = int(INPUTS4_SHORT_MINUTES)
# The FIGO 2015 normal ranges, as in ctg/figo.py. A test compares the two.
NORMAL = {"baseline": (110.0, 160.0), "variability": (5.0, 25.0)}
# The display check "possible prolonged". A choice of this site, not a rule of FIGO or ctg/.
# Fixed on 2026-12-28 before any recording was counted: the shortest time that ctg/ calls an
# event. A shorter recovery is not an event of its own. Not to be tuned by record.
MAX_RECOVERY_SECONDS = MIN_EVENT_SECONDS
COUNTS = {
    "accelerations": "acceleration",
    "variable": "variable",
    "early": "early",
    "late": "late",
    "prolonged": "prolonged",
}


def normal_range(name: str, value: float | None) -> str | None:
    if value is None:
        return None
    low, high = NORMAL[name]
    return "outside, low" if value < low else "outside, high" if value > high else "inside"


def _series(values: np.ndarray, step: int) -> list[float | None]:
    return [None if np.isnan(v) else round(float(v), 1) for v in values[::step]]


def _seconds(start: int, end: int, fs: float) -> dict[str, int]:
    return {"start": int(start / fs), "end": ceil(end / fs)}


def _accelerations(window: Inputs5Window) -> list[tuple[int, int]]:
    """Where the accelerations are that ``count_accelerations`` counts."""
    level = window.baseline_60min
    above = np.isfinite(window.leveled) & (window.leveled >= level + ACCEL_DECEL_BPM)
    found = [(a, b) for a, b in _runs(above) if (b - a) / window.fs >= MIN_EVENT_SECONDS]
    if len(found) != count_accelerations(window.leveled, window.fs, level):
        raise RuntimeError("the marked accelerations differ from the counted ones")
    return found


def _marks(window: Inputs5Window, uc: np.ndarray, usable: np.ndarray) -> list[tuple[int, int, str]]:
    return sorted(
        [
            *window.events(),
            *((a, b, "acceleration") for a, b in _accelerations(window)),
            *((a, b, "contraction") for a, _peak, b in contractions_on_usable_uc(uc, window.fs, usable)),
        ]
    )


def _possible_prolonged(falls: list[tuple[int, int, str]], fs: float) -> list[tuple[int, int]]:
    """Neighbouring decelerations with only brief recoveries between them, over 3 minutes together.

    A group with a deceleration that ctg/ already counts as prolonged is left out.
    """
    groups: list[list[tuple[int, int, str]]] = []
    for fall in falls:
        if groups and (fall[0] - groups[-1][-1][1]) / fs <= MAX_RECOVERY_SECONDS:
            groups[-1].append(fall)
        else:
            groups.append([fall])
    return [
        (group[0][0], group[-1][1])
        for group in groups
        if len(group) > 1
        and (group[-1][1] - group[0][0]) / fs > INPUTS4_PROLONGED_SECONDS
        and all(kind != "prolonged" for _a, _b, kind in group)
    ]


def _readings(
    valid: np.ndarray, usable: np.ndarray, starts: dict[str, list[int]], first: int, last: int
) -> dict[str, Any]:
    """Missing signal and counts for samples ``first`` to ``last``. A mark counts where it starts."""
    share = float(np.mean(valid[first:last]))
    counts = {kind: sum(first <= start < last for start in where) for kind, where in starts.items()}
    # More than half must be valid, as everywhere in this project.
    assessed = share > MIN_VALID_FRACTION
    contractions = float(np.mean(usable[first:last])) > MIN_VALID_FRACTION
    return {
        "missing": round(100 * (1 - share), 1),
        **{field: counts[kind] if assessed else None for field, kind in COUNTS.items()},
        "contractions": counts["contraction"] if contractions else None,
    }


def _levels(baseline: float | None, variability: float | None) -> dict[str, Any]:
    levels = {
        "baseline": None if baseline is None else round(float(baseline), 1),
        "variability": None if variability is None or np.isnan(variability) else round(float(variability), 1),
    }
    return levels | {f"{name}_range": normal_range(name, value) for name, value in levels.items()}


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    """Read up to 60 minutes ending at sample ``end``.

    The hour, its events and its last column are the inputs of v7 (inputs-5). Baseline and
    variability of an earlier column are the same 10-minute fields, taken at the end of that
    column. Counts are of the marks on the trace, which use the baseline of the hour. Minutes
    that were never recorded count as missing.
    """
    window = analysis_window(fhr, uc, fs, end)
    uc_hour = np.full(window.fhr.size, np.nan) if window.uc is None else window.uc
    usable = usable_uc_mask(uc_hour, fs)
    marks = _marks(window, uc_hour, usable)

    size = int(round(HOUR * 60 * fs))
    width = int(round(COLUMN * 60 * fs))
    before = size - window.fhr.size  # samples of the hour that were never recorded
    valid = np.r_[np.zeros(before, dtype=bool), np.isfinite(window.fhr)]
    usable_hour = np.r_[np.zeros(before, dtype=bool), usable]
    starts = {kind: [a + before for a, _b, k in marks if k == kind] for kind in (*COUNTS.values(), "contraction")}

    columns = []
    for first in range(0, size, width):
        last = first + width
        row = _readings(valid, usable_hour, starts, first, last)
        fields: dict[str, Any] = {}
        if row["accelerations"] is not None:
            fields = short_window_fields(fhr, uc, fs, end - size + last)
        minutes = {"from": first // width * COLUMN - HOUR, "to": last // width * COLUMN - HOUR}
        columns.append(minutes | row | _levels(fields.get("baseline_bpm"), fields.get("variability_bpm")))

    hour = {"from": -HOUR, "to": 0} | _readings(valid, usable_hour, starts, 0, size)
    level = window.baseline_60min
    assessed = hour["accelerations"] is not None
    spread = variability_bpm(window.leveled, fs, baseline=level)
    hour |= _levels(level, spread) if assessed else _levels(None, None)

    falls = [mark for mark in marks if mark[2] not in ("acceleration", "contraction")]
    step = int(fs)
    return {
        "columns": columns,
        "hour": hour,
        "marks": [_seconds(a + before, b + before, fs) | {"kind": kind} for a, b, kind in marks],
        "possible_prolonged": [_seconds(a + before, b + before, fs) for a, b in _possible_prolonged(falls, fs)],
        "trace": {
            "fhr": _series(window.fhr, step),
            "uc": _series(uc_hour, step),
            "baseline": _series(window.baseline, step * int(LOCAL_BASELINE_STEP_SECONDS)),
            "uc_unusable": [_seconds(a + before, b + before, fs) for a, b in _runs(~usable)],
        },
    }
