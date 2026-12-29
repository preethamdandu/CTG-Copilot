"""Why the site and the experts differ: long falls that the experts do not have, and accelerations that the site misses.

    PYTHONPATH=. python scripts/expert_causes.py

One ingredient is replaced at a time: the same rules for falls and accelerations are run on the experts' own baseline. An error that
goes away then comes from the baseline. The rest is sorted by what the heart rate and the experts' marks show there. Nothing here is a
new version, and no measurement of the site changes. Writes totals only, to docs/expert_causes.json. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from ctg.config import repo_root
from ctg.features import ACCEL_DECEL_BPM, MIN_EVENT_SECONDS
from ctg.preprocess import fill_short_gaps
from scripts.expert_check import FOLDER, FS, SHARED_SECONDS, Event, Expert, clean_rate, events_of_lists, experts, match, read_fhr, score, seconds
from scripts.expert_madi import scored_rate
from viewer import measure
from viewer.hour import SECONDS, _last_hour

OUT = repo_root() / "docs" / "expert_causes.json"
HOUR_SAMPLES = SECONDS * FS
Events = dict[str, list[Event]]
Reader = Callable[[np.ndarray, int], tuple[np.ndarray, list[measure.Fall], list[tuple[float, float]]]]


def hours(rate: np.ndarray) -> Iterator[tuple[int, np.ndarray]]:
    """The windows of the check, as the site sees them: the first sample, and an hour of heart rate."""
    for end in range(rate.size, 0, -HOUR_SAMPLES):
        hour = _last_hour(fill_short_gaps(rate[:end].copy(), fs=FS), FS, end)
        if np.isfinite(rate[max(0, end - HOUR_SAMPLES) : end]).any():
            yield end - HOUR_SAMPLES, hour


def site_line(hour: np.ndarray, _start: int) -> np.ndarray:
    grid = measure.baseline_line(measure.per_second(hour, FS))
    return np.interp(np.arange(hour.size) / FS, np.arange(0, SECONDS, measure.GRID_SECONDS), grid)


def site_events(hour: np.ndarray, line: np.ndarray) -> tuple[list[measure.Fall], list[tuple[float, float]]]:
    return measure.find_falls(hour, line, FS), measure.find_accelerations(hour, line, FS)


def read_with(rate: np.ndarray, liner: Callable[[np.ndarray, int], np.ndarray], finder: Callable[..., Any] = site_events) -> tuple[np.ndarray, Events]:
    """As ``site_reading``, but with any baseline and any rules for the events. Lengths are rounded as the site shows them."""
    whole = np.full(rate.size, np.nan)
    events: Events = {"falls": [], "accelerations": [], "long": []}

    def shown(start: int, first: float, last: float) -> Event:
        return start / FS + int(first), start / FS + int(np.ceil(last))

    for start, hour in hours(rate):
        line = liner(hour, start)
        whole[max(0, start) : start + HOUR_SAMPLES] = line[max(0, -start) :]
        falls, rises = finder(hour, line)
        events["falls"] += [shown(start, f.start, f.end) for f in falls]
        events["long"] += [shown(start, f.start, f.end) for f in falls if measure.shown_seconds(f.seconds) > measure.PROLONGED_SECONDS]
        events["accelerations"] += [shown(start, a, b) for a, b in rises]
    return whole, {name: sorted(some) for name, some in events.items()}


def expert_line(expert: Expert) -> Callable[[np.ndarray, int], np.ndarray]:
    def line(hour: np.ndarray, start: int) -> np.ndarray:
        return expert.baseline[np.clip(np.arange(start, start + hour.size), 0, expert.baseline.size - 1)]

    return line


def _shared(one: Event, two: Event) -> float:
    return min(one[1], two[1]) - max(one[0], two[0])


def _side(event: Event, line: np.ndarray, true: np.ndarray) -> str:
    part = slice(round(event[0] * FS), round(event[1] * FS))
    return "baseline too high" if np.nanmedian(line[part] - true[part]) > 0 else "baseline too low"


def long_fall_cause(event: Event, line: np.ndarray, true: np.ndarray, still_long: list[Event], marked: list[Event]) -> str:
    """``still_long``: long falls of the same rules on the experts' baseline. ``marked``: all falls of the experts."""
    if not any(_shared(event, other) > SHARED_SECONDS for other in still_long):
        return _side(event, line, true)
    inside = [fall for fall in marked if _shared(event, fall) > SHARED_SECONDS]
    if not inside:
        return "no fall of the experts"
    if any(b - a > measure.PROLONGED_SECONDS for a, b in inside):
        return "matched or left out elsewhere"
    return "falls joined" if len(inside) > 1 else "one shorter fall of the experts"


def acceleration_cause(event: Event, rate: np.ndarray, line: np.ndarray, true: np.ndarray, found_with_true: bool) -> str:
    """``found_with_true``: whether the same rules find it on the experts' baseline."""
    if found_with_true:
        return _side(event, line, true)
    part = slice(round(event[0] * FS), round(event[1] * FS))
    above = rate[part] - true[part]
    if np.isnan(above).any():
        return "missing signal"
    high = above >= ACCEL_DECEL_BPM
    if not high.any():
        return "under 15 bpm"
    edges = np.flatnonzero(np.diff(np.r_[0, high.astype(int), 0]))
    return "15 bpm for under 15 seconds" if (edges[1::2] - edges[::2]).max() / FS < MIN_EVENT_SECONDS else "other"


def short_rise(event: Event, rate: np.ndarray, true: np.ndarray) -> str:
    """Of a rise that is not 15 bpm above the experts' baseline for 15 seconds: what the 3-second middle curve shows, first that fits."""
    part = slice(round(event[0] * FS), round(event[1] * FS))
    above = measure.moving_median(rate[part], FS, measure.CURVE_SECONDS) - true[part]
    if (above >= ACCEL_DECEL_BPM).sum() / FS >= MIN_EVENT_SECONDS:
        return "over 15 bpm for 15 seconds in all, but with interruptions"
    if np.nanmax(above) >= ACCEL_DECEL_BPM and (above >= measure.RETURN_BPM).sum() / FS >= MIN_EVENT_SECONDS:
        return "reaches 15 bpm, and is over 5 bpm for 15 seconds"
    return "less than that"


def causes_of(expert: Expert) -> dict[str, Any]:
    raw, _uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate = clean_rate(raw, expert.unreliable)
    bridged = np.concatenate([hour[max(0, -start) :] for start, hour in reversed(list(hours(rate)))]) if rate.size else rate
    line, site = read_with(rate, site_line)
    _line, on_true = read_with(rate, expert_line(expert))
    marked = {"falls": seconds(expert.falls), "accelerations": seconds(expert.accelerations)}
    kept = {name: events_of_lists(some, rate, expert.not_to_analyse) for name, some in (("site", site), ("true", on_true), ("experts", marked))}

    paired = {i for i, _j in match(kept["site"]["long"], kept["experts"]["long"])}
    alone = [event for i, event in enumerate(kept["site"]["long"]) if i not in paired]
    found = {j for _i, j in match(kept["site"]["accelerations"], kept["experts"]["accelerations"])}
    found_true = {j for _i, j in match(kept["true"]["accelerations"], kept["experts"]["accelerations"])}
    missed = [(j, event) for j, event in enumerate(kept["experts"]["accelerations"]) if j not in found]

    def gap(event: Event) -> bool:
        return bool(np.isnan(bridged[round(event[0] * FS) : round(event[1] * FS)]).any())

    def inside(event: Event) -> int:
        return sum(_shared(event, fall) > SHARED_SECONDS for fall in marked["falls"])

    return {
        "long_falls": Counter(long_fall_cause(event, line, expert.baseline, on_true["long"], marked["falls"]) for event in alone),
        "accelerations": Counter(acceleration_cause(event, bridged, line, expert.baseline, j in found_true) for j, event in missed),
        "short_accelerations": Counter(
            short_rise(event, bridged, expert.baseline)
            for j, event in missed
            if acceleration_cause(event, bridged, line, expert.baseline, j in found_true) == "15 bpm for under 15 seconds"
        ),
        "away": _seconds_away(line, expert, raw),
        "moves": (float(np.std(line)), float(np.std(expert.baseline))),
        "long_falls_also": Counter(name for event in alone for name, yes in (
            ("missing signal inside", gap(event)), ("no expert fall inside", inside(event) == 0), ("one expert fall inside", inside(event) == 1),
            ("two or more expert falls inside", inside(event) > 1)) if yes),
        "kept": kept,
    }


def _seconds_away(line: np.ndarray, expert: Expert, raw: np.ndarray) -> Counter[str]:
    """Samples that count for MADI, by how far the site's baseline is from the experts'."""
    away = (line - expert.baseline)[scored_rate(raw, expert) != 0]
    return Counter({"all": away.size, "over 5 bpm above": int((away > 5).sum()), "over 5 bpm below": int((away < -5).sum()), "above": int((away > 0).sum())})


def measure_causes() -> dict[str, Any]:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        rows = list(pool.map(causes_of, experts()))
    result: dict[str, Any] = {name: dict(sum((row[name] for row in rows), Counter()).most_common()) for name in ("long_falls", "accelerations", "short_accelerations", "long_falls_also")}
    away: Counter[str] = sum((row["away"] for row in rows), Counter())
    result["baseline_percent_of_time"] = {name: round(100 * number / away["all"], 1) for name, number in away.items() if name != "all"}
    ours, theirs = np.median([row["moves"] for row in rows], axis=0)
    result["baseline_standard_deviation_bpm"] = {"site": round(float(ours), 1), "experts": round(float(theirs), 1)}
    kept = [row["kept"] for row in rows]
    result["with_expert_baseline"] = {sort: score(kept, "true", sort, match) for sort in ("falls", "accelerations", "long")}
    return result


def main() -> None:
    result = measure_causes()
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
