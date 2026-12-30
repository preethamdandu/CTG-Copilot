"""Score the candidate versions against the experts by cross-validation. Rules: part 2 of docs/expert_check_rules.md.

    PYTHONPATH=. python scripts/expert_versions.py 1 2 3

Settings are chosen on four folds of recordings and scored on the fifth. The versions and their settings are written down in
docs/expert_versions.md first. Writes totals only, to docs/expert_versions.json. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from itertools import product
from typing import Any

import numpy as np

from ctg.config import repo_root
from scripts import candidates, expert_check, new_reading
from scripts.expert_causes import hours, site_line
from scripts.expert_check import FOLDER, FS, RESAMPLE_SEED, RESAMPLES, Event, Expert, clean_rate, events_of_lists, experts, f1, match, read_fhr, seconds
from scripts.expert_madi import madi, scored_rate
from viewer import measure
from viewer.hour import SECONDS

OUT = repo_root() / "docs" / "expert_versions.json"
Settings = dict[str, Any]


def grid(**values: tuple[float, ...]) -> list[Settings]:
    return [dict(zip(values, some, strict=True)) for some in product(*values.values())]


PRESENT: Settings = {}  # the present rules of the site
MEDIANS = grid(window=(300, 600, 900, 1200), steady=(8, 15), trim=(8, 12, 18))
RISES = grid(back=(5, 10), high=(0, 5, 10), join=(0, 15))
FALLS = grid(join=(15, 30, 60), back_seconds=(5, 15), low=(0, 5, 10))


TRAINED = grid(window=(300, 600, 900), power=(1, 2), trim=(8, 12, 18))


# The hold of version 6, after the list was shortened on the development seeds of the invented traces
HOLDS = [{**hold, "steady": 15, "window": w, "trim": t} for w in (600, 900) for t in (8, 12, 18) for hold in ({"accept": 900, "sudden": 60, "near": 5}, {"accept": 900, "sudden": 60, "near": 10}, {"accept": 900, "sudden": 120, "near": 5})]
WIDE_FALLS = grid(join=(60,), back_seconds=(5, 15), low=(0, 5, 10))


@dataclass(frozen=True)
class Version:
    lines: list[Settings] = field(default_factory=lambda: [PRESENT])
    falls: list[Settings] = field(default_factory=lambda: [PRESENT])
    rises: list[Settings] = field(default_factory=lambda: [PRESENT])


VERSIONS = {
    "present": Version(),
    "1": Version(MEDIANS),
    "2": Version(MEDIANS, rises=RISES),
    "3": Version(MEDIANS, FALLS, RISES),
    "4": Version(TRAINED, FALLS, RISES),
    "5": Version(rises=RISES),
    "6": Version(HOLDS, WIDE_FALLS, RISES),
    "7": Version([{**some, "part_way": 0.5} for some in HOLDS], WIDE_FALLS, RISES),
}


def key(settings: Settings) -> str:
    return " ".join(f"{name}={value:g}" for name, value in settings.items()) or "present"


def draw(hour: np.ndarray, start: int, settings: Settings, model: new_reading.Model | None = None) -> np.ndarray:
    """The baseline of one hour at 4 values per second."""
    if not settings:
        return site_line(hour, start)
    rate = measure.per_second(hour, FS)
    if "power" in settings:
        assert model is not None
        weight = np.maximum(model.chance(new_reading.features(rate)), new_reading.LEAST_WEIGHT) ** settings["power"]
        points = new_reading.median_line(rate, settings["window"], trim=settings["trim"], weight=weight)
    else:
        points = candidates.line_points(rate, settings)
    return np.interp(np.arange(hour.size) / FS, np.arange(0, SECONDS, measure.GRID_SECONDS), points)


def _counts(mine: list[Event], theirs: list[Event]) -> tuple[int, int, int]:
    return len(match(mine, theirs)), len(mine), len(theirs)


def read_all(job: tuple[Expert, list[Settings], list[Settings], list[Settings], new_reading.Model | None]) -> dict[str, dict[str, Any]]:
    """One recording with every setting: MADI, and (found, marked, true) for falls, long falls and accelerations."""
    expert, lines, fall_rules, rise_rules, model = job
    raw, _uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate, scored = clean_rate(raw, expert.unreliable), scored_rate(raw, expert)
    windows = [(start, hour, new_reading.curves(hour, FS)) for start, hour in hours(rate)]

    def keep(events: dict[str, list[Event]]) -> dict[str, list[Event]]:
        return events_of_lists(events, rate, expert.not_to_analyse)

    true = keep({"falls": seconds(expert.falls), "accelerations": seconds(expert.accelerations)})
    result: dict[str, dict[str, Any]] = {}
    for settings in lines:
        whole, drawn = np.full(rate.size, np.nan), []
        for start, hour, _made in windows:
            line = draw(hour, start, settings, model)
            drawn.append(line)
            whole[max(0, start) : start + hour.size] = line[max(0, -start) :]
        row: dict[str, Any] = {"madi": 100 * madi(scored, expert.baseline, whole), "falls": {}, "rises": {}}
        for rule in fall_rules:
            falls: list[Event] = []
            long: list[Event] = []
            for (start, hour, made), line in zip(windows, drawn, strict=True):
                for fall in new_reading.find_falls(hour, line, FS, **rule, made=made) if rule else measure.find_falls(hour, line, FS):
                    event = (start / FS + int(fall.start), start / FS + int(np.ceil(fall.end)))
                    falls.append(event)
                    if measure.shown_seconds(fall.seconds) > measure.PROLONGED_SECONDS:
                        long.append(event)
            mine = keep({"falls": sorted(falls), "long": sorted(long)})
            row["falls"][key(rule)] = (*_counts(mine["falls"], true["falls"]), *_counts(mine["long"], true["long"]))
        for rule in rise_rules:
            rises: list[Event] = []
            for (start, hour, made), line in zip(windows, drawn, strict=True):
                found = new_reading.find_rises(hour, line, FS, **rule, made=made) if rule else measure.find_accelerations(hour, line, FS)
                rises += [(start / FS + int(a), start / FS + int(np.ceil(b))) for a, b in found]
            row["rises"][key(rule)] = _counts(keep({"falls": [], "rises": sorted(rises)})["rises"], true["accelerations"])
        result[key(settings)] = row
    return result


Rows = list[dict[str, dict[str, Any]]]


def _sum(rows: Rows, line: str, sort: str, rule: str) -> np.ndarray:
    return np.sum([row[line][sort][rule] for row in rows], axis=0)


def _f1(counts: np.ndarray) -> float:
    return f1(int(counts[0]), int(counts[1]), int(counts[2]))


def choose(rows: Rows, version: Version, present: Rows) -> tuple[str, str, str]:
    """Rule 5 of part 2 and the rule for equal settings, on training recordings only."""
    old_falls, old_rises = _sum(present, "present", "falls", "present"), _sum(present, "present", "rises", "present")

    def fall_facts(line: str, rule: str) -> tuple[bool, tuple[float, float]]:
        c = _sum(rows, line, "falls", rule)
        fine = _f1(c) >= _f1(old_falls) and c[3] >= old_falls[3] and c[4] - c[3] < old_falls[4] - old_falls[3]
        return bool(fine), (_f1(c), -float(c[4] - c[3]))

    options = []
    for settings in version.lines:
        line = key(settings)
        falls = [(*fall_facts(line, key(rule)), key(rule)) for rule in version.falls]
        rises = [(_f1(_sum(rows, line, "rises", key(rule))), key(rule)) for rule in version.rises]
        best_fall = max(falls, key=lambda some: some[:2])  # the first of equal ones
        best_rise = max(rises, key=lambda some: some[0])
        fine = best_fall[0] and best_rise[0] >= _f1(old_rises)
        options.append((not fine, float(np.median([row[line]["madi"] for row in rows])), line, best_fall[2], best_rise[1]))
    return min(options, key=lambda some: some[:2])[2:]


def lessons(expert: Expert) -> tuple[np.ndarray, np.ndarray]:
    """For the trained weight: features of each second with a heart rate, and 1 where the experts marked no event."""
    raw, _uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate = clean_rate(raw, expert.unreliable)
    tables, answers = [], []
    for start, hour in hours(rate):
        slow = measure.per_second(hour, FS)
        minute = (start / FS + np.arange(slow.size) + 0.5) / 60
        event, left_out = np.zeros(slow.size, dtype=bool), ~np.isfinite(slow) | (minute < 0)
        for a, b in (*expert.falls, *expert.accelerations):
            event |= (minute >= a) & (minute < b)
        for a, b in expert.not_to_analyse:
            left_out |= (minute >= a) & (minute < b)
        tables.append(new_reading.features(slow)[~left_out])
        answers.append(1.0 - event[~left_out])
    return np.concatenate(tables), np.concatenate(answers)


def trained_rows(marks: list[Expert], version: Version) -> list[Rows]:
    """The rows for each fold that is held out. No recording is read with a model that was trained on its own fold."""
    names = [expert.name for expert in marks]
    folds = expert_check.folds(names)
    number = {name: k for k, fold in enumerate(folds) for name in fold}
    taught = run(lessons, marks)
    jobs = []
    for out in range(len(folds)):
        models = {}
        for inner in range(len(folds)):
            use = [some for some, name in zip(taught, names, strict=True) if number[name] not in (out, inner)]
            models[inner] = new_reading.train(np.concatenate([t for t, _a in use]), np.concatenate([a for _t, a in use]))
        jobs += [(expert, version.lines, version.falls, version.rises, models[number[expert.name]]) for expert in marks]
    rows = run(read_all, jobs)
    return [rows[k * len(marks) : (k + 1) * len(marks)] for k in range(len(folds))]


def held_out(rows: Rows, version: Version, present: Rows, names: list[str], picks: list[Any] | None = None, by_fold: list[Rows] | None = None) -> dict[str, np.ndarray]:
    """For each recording: MADI and counts with the settings chosen without its fold. ``by_fold``: other rows for each fold."""
    values, counts = np.full(len(names), np.nan), np.zeros((len(names), 9))
    for number, fold in enumerate(expert_check.folds(names)):
        rows = by_fold[number] if by_fold else rows
        inside = np.isin(names, fold)
        others = np.flatnonzero(~inside)
        line, fall, rise = choose([rows[k] for k in others], version, [present[k] for k in others])
        if picks is not None:
            picks.append([line, fall, rise])
        for k in np.flatnonzero(inside):
            values[k] = rows[k][line]["madi"]
            counts[k] = [*rows[k][line]["falls"][fall], *rows[k][line]["rises"][rise]]
    return {"madi": values, "counts": counts}


def totals(counts: np.ndarray) -> dict[str, float]:
    c = counts.sum(axis=0)
    return {"falls_f1": _f1(c[:3]), "accelerations_f1": _f1(c[6:]), "long_matched": int(c[3]), "long_unmatched": int(c[4] - c[3])}


def intervals(result: dict[str, np.ndarray]) -> dict[str, list[float]]:
    """95%, by drawing the recordings again with replacement."""
    drawn = np.random.default_rng(RESAMPLE_SEED).integers(0, result["madi"].size, (RESAMPLES, result["madi"].size))
    c = result["counts"][drawn].sum(axis=1)
    values = {
        "madi": np.median(result["madi"][drawn], axis=1),
        "falls_f1": 2 * c[:, 0] / (c[:, 1] + c[:, 2]),
        "accelerations_f1": 2 * c[:, 6] / (c[:, 7] + c[:, 8]),
        "long_matched": c[:, 3],
        "long_unmatched": c[:, 4] - c[:, 3],
    }
    return {name: [round(float(v), 3) for v in np.percentile(some, [2.5, 97.5])] for name, some in values.items()}


def table_rows(saved: dict[str, Any]) -> list[str]:
    """The table of docs/expert_versions.md. A test compares the two."""
    rows = []
    for name in ("present", *(some for some in VERSIONS if some != "present" and some in saved)):
        r = saved[name]

        def cell(value: str, sort: str, r: dict[str, Any] = r) -> str:
            low, high = r["intervals"][sort]
            return f"{value} ({low:g} to {high:g})" if sort.startswith("long") else f"{value} ({low:.2f} to {high:.2f})"

        change = "" if name == "present" else "{:.2f} ({:.2f} to {:.2f})".format(*r["madi_difference"]).replace("-", "−")
        cells = [
            name, cell(f"{r['madi']:.2f}%", "madi"), change, cell(f"{r['falls_f1']:.3f}", "falls_f1"), cell(f"{r['accelerations_f1']:.3f}", "accelerations_f1"),
            cell(str(r["long_matched"]), "long_matched"), cell(str(r["long_unmatched"]), "long_unmatched"), "" if name == "present" else "yes" if r["better"] else "no",
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return rows


def report(result: dict[str, np.ndarray], old: dict[str, np.ndarray], picks: list[Any]) -> dict[str, Any]:
    new_totals, old_totals = totals(result["counts"]), totals(old["counts"])
    return {
        "madi": round(float(np.median(result["madi"])), 2),
        **{name: round(value, 3) for name, value in new_totals.items()},
        "intervals": intervals(result),
        "madi_difference": [round(v, 2) for v in expert_check.madi_difference(result["madi"], old["madi"])],
        "accelerations_difference": [round(v, 3) for v in expert_check.f1_difference(result["counts"][:, 6:], old["counts"][:, 6:])],
        "better": expert_check.is_better(result["madi"], new_totals, old["madi"], old_totals),
        "chosen": picks,
    }


def settings_of(name: str) -> tuple[Settings, Settings, Settings]:
    """The frozen settings of a version, from their written form."""
    version, chosen = VERSIONS[name], json.loads(OUT.read_text())[name]["chosen_on_all"]
    line, falls, rises = (next(s for s in some if key(s) == text) for some, text in zip((version.lines, version.falls, version.rises), chosen, strict=True))
    return line, falls, rises


def run(work: Callable[[Any], Any], jobs: list[Any]) -> list[Any]:
    os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        return list(pool.map(work, jobs))


def main(which: list[str]) -> None:
    marks = experts()
    names = [expert.name for expert in marks]
    versions = [VERSIONS[name] for name in which]
    trained = {name: any("power" in s for s in VERSIONS[name].lines) for name in which}

    def every(sort: str) -> list[Settings]:
        return [PRESENT, *{key(s): s for v in versions for s in getattr(v, sort) if s and "power" not in s}.values()]

    rows = run(read_all, [(expert, every("lines"), every("falls"), every("rises"), None) for expert in marks])
    old = held_out(rows, VERSIONS["present"], rows, names)
    saved = json.loads(OUT.read_text()) if OUT.is_file() else {}
    saved["present"] = report(old, old, [])
    for name, version in zip(which, versions, strict=True):
        picks: list[Any] = []
        by_fold = trained_rows(marks, version) if trained[name] else None
        if not by_fold:
            final = choose(rows, version, rows)  # for a frozen version: the same choice on all 66
        saved[name] = report(held_out(rows, version, rows, names, picks, by_fold), old, picks) | ({} if by_fold else {"chosen_on_all": list(final)})
    OUT.write_text(json.dumps(saved, indent=1) + "\n")
    print("\n".join(table_rows(saved)))
    print({name: saved[name].get("chosen_on_all") for name in which})


if __name__ == "__main__":
    main(sys.argv[1:] or [name for name in VERSIONS if name != "present"])
