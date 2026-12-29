"""What the pages show of an hour: the readings of viewer/hour.py, with returns inside long falls and "Look at first".

The rules are in docs/display_rules.md, sections 15 and 16. Nothing here measures, adds or removes a
fall or an alert. viewer/measure.py and viewer/hour.py are the scored rules and stay as they are.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ctg.features import _runs
from ctg.preprocess import fill_short_gaps
from viewer import hour, measure

LONG_FALLS = ("fall_3", "fall_5")
FIRST = ("fall_5", "slow", "variability_low", "variability_30")
SHORT_RETURN_SECONDS = 5
ENDS_SECONDS = 10  # of a fall, not searched for returns


def count_returns(away: np.ndarray, fs: float, fall: measure.Fall) -> int:
    """``away`` is the rate minus the baseline, with signal jumps bridged."""
    first, last = (int(round(second * fs)) for second in (fall.start + ENDS_SECONDS, fall.end - ENDS_SECONDS))
    back = away[first:last] >= -measure.RETURN_BPM  # false where the signal is missing
    return sum((end - start) / fs >= SHORT_RETURN_SECONDS for start, end in _runs(back))


def _returns(fhr: np.ndarray, fs: float, end: int, minutes: int) -> dict[int, int]:
    """The returns of each long fall, by its first second. The rate and the falls are those of ``read_so_far``."""
    step, now = int(round(fs)), 60 * minutes
    cut = max(0, end - (hour.SECONDS - now) * step)
    rate = hour._last_hour(np.r_[fill_short_gaps(np.asarray(fhr, dtype=float)[:cut], fs=fs), np.full(end - cut, np.nan)], fs, end)[: now * step]
    points = np.arange(0, now, measure.GRID_SECONDS)
    line = np.interp(np.arange(rate.size) / fs, points, measure.baseline_line(measure.per_second(rate, fs)))
    away = measure.without_jumps(rate, fs) - line
    return {int(fall.start): count_returns(away, fs, fall) for fall in measure.find_falls(rate, line, fs) if fall.seconds > measure.PROLONGED_SECONDS}


def looked_at_first(alert: dict[str, Any]) -> bool:
    if "now" in alert:
        return False
    return alert["kind"] in FIRST or (alert["kind"] == "fall_3" and alert.get("unrecovered") == "end")


def with_first(alerts: list[dict[str, Any]], groups: dict[str, list[Any]]) -> dict[str, list[Any]]:
    """Move the alerts to look at first into their own group. Every other one stays in its group."""
    first = {k for k, alert in enumerate(alerts) if looked_at_first(alert)}
    kept: dict[str, list[Any]] = {}
    left: list[int] = []  # details of a line that moved up
    for name in ("heart", "limit"):
        kept[name] = []
        for line in groups[name]:
            details = [k for k in line["details"] if k not in first]
            if line["main"] in first:
                left += details
            else:
                kept[name].append({"main": line["main"], "details": details})
    left.sort()
    again = measure.group_alerts([alerts[k] for k in left])
    for name, lines in kept.items():
        lines += [{"main": left[line["main"]], "details": [left[k] for k in line["details"]]} for line in again[name]]
        lines.sort(key=lambda line: line["main"])
    return {"now": groups["now"], "first": [{"main": k, "details": []} for k in sorted(first)], **kept, "signal": groups["signal"]}


def _shown(data: dict[str, Any], fhr: np.ndarray, fs: float, end: int, minutes: int) -> dict[str, Any]:
    alerts = data["alerts"]
    if any(alert["kind"] in LONG_FALLS for alert in alerts):
        returns = _returns(fhr, fs, end, minutes)
        alerts = [a | {"returns": returns[a["start"]]} if a["kind"] in LONG_FALLS and returns[a["start"]] else a for a in alerts]
    return data | {"alerts": alerts, "alert_groups": with_first(alerts, data["alert_groups"])}


def read_hour(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int) -> dict[str, Any]:
    return read_so_far(fhr, uc, fs, end, hour.HOUR)


def read_so_far(fhr: np.ndarray, uc: np.ndarray | None, fs: float, end: int, minutes: int) -> dict[str, Any]:
    return _shown(hour.read_so_far(fhr, uc, fs, end, minutes), fhr, fs, end, minutes)


def read_recording(fhr: np.ndarray, uc: np.ndarray | None, fs: float, stage_two: int | None) -> dict[str, Any]:
    end = stage_two or int(np.asarray(fhr).size)
    return _shown(hour.read_recording(fhr, uc, fs, stage_two), fhr, fs, end, hour.HOUR)


def filters(data: dict[str, Any]) -> list[str]:
    """The filters of the recordings list that this hour belongs to."""
    first = bool(data["alert_groups"]["first"])
    return [*(["first"] if first else []), *(name for name in hour.filters(data) if name != "none" or not first)]
