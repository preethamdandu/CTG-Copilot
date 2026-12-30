"""Compare the site's falls and accelerations with the marks of human experts. Rules: docs/expert_check_rules.md.

    PYTHONPATH=. python scripts/expert_check.py

Needs the FHRMA dataset (Boudet and others, GPL-3.0) at commit 407a279 in data/external/fhrma, which git ignores. Nothing of it is
in this repository. Only the 66 files with expert marks in traindata are read. The files in testdata are for a later blind test and
are refused. Writes totals only, to docs/expert_check.json. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import loadmat

from ctg.config import repo_root
from scripts.matching import pair
from viewer.hour import SECONDS, read_hour
from viewer.measure import GRID_SECONDS, PROLONGED_SECONDS

FOLDER = repo_root() / "data" / "external" / "fhrma" / "FHRMAdataset"
OUT = repo_root() / "docs" / "expert_check.json"
FS = 4
LOWEST_BPM, HIGHEST_BPM = 50, 220
MAX_MISSING = 1 / 3
MAX_NOT_TO_ANALYSE = 1 / 2
SHARED_SECONDS = 5
FILES = 66
SITE = "This site"
FOLDS, FOLD_SEED = 5, 20261230
RESAMPLES, RESAMPLE_SEED = 10000, 20261231

Event = tuple[float, float]  # seconds from the start of the recording


@dataclass(frozen=True)
class Expert:
    """The marks of the experts on one recording. All parts are in minutes, as in the file."""

    name: str
    baseline: np.ndarray
    accelerations: np.ndarray
    falls: np.ndarray
    unreliable: np.ndarray
    not_to_analyse: np.ndarray


def spans(values: Any) -> np.ndarray:
    """Start and end of each part. An empty list and a single part have another shape in the file."""
    return np.asarray(values, dtype=float).reshape(-1, 2)


def _rows(name: str) -> dict[str, Any]:
    """The entries of the 66 training files, by file name. Entries of the blind files are dropped unread."""
    data = loadmat(FOLDER / "analyses" / f"{name}.mat", squeeze_me=True, struct_as_record=False, variable_names=["data"])["data"]
    return {str(row.filename): row for row in data if str(row.filename).startswith("train")}


@cache
def experts() -> list[Expert]:
    rows = _rows("expertAnalyses")
    if len(rows) != FILES or any(row.trainingData != 1 for row in rows.values()):
        raise ValueError("the expert marks are not those of the 66 training files")
    return [
        Expert(name, np.asarray(r.baseline, dtype=float), spans(r.accelerations), spans(r.decelerations), spans(r.unreliableSignal), spans(r.notToAnalyse))
        for name, r in sorted(rows.items())
    ]


@cache
def method(name: str) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Baseline, accelerations and falls of a published method, for each training file."""
    return {file: (np.asarray(r.baseline, dtype=float), spans(r.accelerations), spans(r.decelerations)) for file, r in _rows(name).items()}


def methods() -> list[str]:
    return sorted(path.stem for path in (FOLDER / "analyses").glob("*_*.mat"))


def read_fhr(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Heart rate (the larger of the two channels) and contractions, 4 per second."""
    if not path.name.startswith("train"):
        raise PermissionError("only the training files may be read")
    return samples(path)


def samples(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """For any file. Only ``read_fhr`` and scripts/blind_export.py call it."""
    sample = np.dtype([("one", "<u2"), ("two", "<u2"), ("uc", "u1"), ("unused", "u1")])
    data = np.fromfile(path, dtype=sample, offset=4)
    return np.maximum(data["one"], data["two"]) / 4.0, data["uc"] / 2.0


def part(minutes: np.ndarray, size: int) -> slice:
    first, last = (int(np.floor(60 * FS * m + 0.5)) for m in minutes)
    return slice(max(0, first), min(size, last))


def clean_rate(rate: np.ndarray, unreliable: np.ndarray) -> np.ndarray:
    """NaN where the rate is out of range or the experts call the signal unreliable."""
    rate = np.where((rate < LOWEST_BPM) | (rate > HIGHEST_BPM), np.nan, rate)
    for minutes in unreliable:
        rate[part(minutes, rate.size)] = np.nan
    return rate


def window_edges(samples: int) -> list[float]:
    """Seconds at which one window of an hour ends and the next begins, counted back from the end."""
    return sorted(first / FS for first in range(samples - SECONDS * FS, 0, -SECONDS * FS))


def site_reading(rate: np.ndarray, uc: np.ndarray, read: Callable[..., dict[str, Any]] = read_hour) -> tuple[np.ndarray, dict[str, list[Event]]]:
    """The site's own reading, an hour at a time: the baseline for each sample, and the events. ``read``: another version."""
    line = np.full(rate.size, np.nan)
    events: dict[str, list[Event]] = {"falls": [], "accelerations": [], "long": []}
    for end in range(rate.size, 0, -SECONDS * FS):
        start = end - SECONDS * FS  # below zero for the first, shorter part of a recording
        if not np.isfinite(rate[max(0, start) : end]).any():
            continue
        data = read(rate, uc, FS, end)
        drawn = np.array([np.nan if v is None else v for v in data["trace"]["baseline"]])
        hour = np.interp(np.arange(SECONDS * FS) / FS, np.arange(0, SECONDS, GRID_SECONDS), drawn)
        line[max(0, start) : end] = hour[max(0, -start) :]
        for mark in data["marks"]:
            event = (start / FS + mark["start"], start / FS + mark["end"])
            if mark["kind"] == "acceleration":
                events["accelerations"].append(event)
            elif mark["kind"] == "fall":
                events["falls"].append(event)
                if mark["seconds"] > PROLONGED_SECONDS:
                    events["long"].append(event)
    return line, {name: sorted(found) for name, found in events.items()}


def keep_events(events: list[Event], rate: np.ndarray, not_to_analyse: np.ndarray, edges: bool = True) -> list[Event]:
    """Without events that lie too much in missing signal or in parts not to analyse, or, with ``edges``, that a window edge cuts."""
    cuts = window_edges(rate.size) if edges else []
    kept = []
    for start, end in events:
        here = rate[round(start * FS) : round(end * FS)]
        if here.size == 0 or np.isnan(here).mean() > MAX_MISSING or any(start <= edge <= end for edge in cuts):
            continue
        away = sum(max(0.0, min(end, 60 * b) - max(start, 60 * a)) for a, b in not_to_analyse)
        if away <= MAX_NOT_TO_ANALYSE * (end - start):
            kept.append((start, end))
    return kept


def match(first: list[Event], second: list[Event]) -> list[tuple[int, int]]:
    """One to one, the longest shared time first. More than 5 seconds must be shared."""
    shared = []
    for i, (a, b) in enumerate(first):
        for j, (c, d) in enumerate(second):
            both = min(b, d) - max(a, c)
            if both > SHARED_SECONDS:
                shared.append((-both, i, j))
    pairs: list[tuple[int, int]] = []
    for _both, i, j in sorted(shared):
        if all(i != k and j != m for k, m in pairs):
            pairs.append((i, j))
    return pairs


def f1(pairs: int, first: int, second: int) -> float:
    return 2 * pairs / (first + second) if first + second else 0.0


def seconds(minutes: np.ndarray) -> list[Event]:
    return [(60 * float(a), 60 * float(b)) for a, b in minutes]


def _long(events: list[Event]) -> list[Event]:
    return [(a, b) for a, b in events if b - a > PROLONGED_SECONDS]


def events_of_lists(events: dict[str, list[Event]], rate: np.ndarray, not_to_analyse: np.ndarray, edges: bool = True) -> dict[str, list[Event]]:
    """The events that count. The falls over 3 minutes are taken from the falls when they are not given."""
    return {sort: keep_events(some, rate, not_to_analyse, edges) for sort, some in ({"long": _long(events["falls"])} | events).items()}


def events_of(expert: Expert) -> dict[str, dict[str, list[Event]]]:
    """The events that count, on one recording: of the experts, the site and each published method."""
    raw, uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate = clean_rate(raw, expert.unreliable)
    found = {"experts": {"falls": seconds(expert.falls), "accelerations": seconds(expert.accelerations)}, SITE: site_reading(rate, uc)[1]}
    for name in methods():
        _line, accelerations, falls = method(name)[expert.name]
        found[name] = {"falls": seconds(falls), "accelerations": seconds(accelerations)}
    return {who: events_of_lists(events, rate, expert.not_to_analyse) for who, events in found.items()}


def score(recordings: list[dict[str, dict[str, list[Event]]]], who: str, sort: str, matching: Callable[..., list[tuple[int, int]]]) -> dict[str, Any]:
    """Totals over all recordings."""
    counts = [(len(matching(r[who][sort], r["experts"][sort])), len(r[who][sort]), len(r["experts"][sort])) for r in recordings]
    pairs, marked, true = (sum(column) for column in zip(*counts, strict=True))
    return {"found": pairs, "marked": marked, "experts": true, "f1": round(f1(pairs, marked, true), 3)}


def folds(names: list[str]) -> list[list[str]]:
    """The fixed parts for cross-validation, by recording."""
    mixed = np.random.default_rng(FOLD_SEED).permutation(sorted(names))
    return [sorted(str(name) for name in mixed[k::FOLDS]) for k in range(FOLDS)]


def madi_difference(new: np.ndarray, old: np.ndarray) -> tuple[float, float, float]:
    """The median MADI of the new version minus that of the old one, with its 95% interval. One value per recording, in the same order.

    The recordings are drawn again with replacement, the same ones for both versions.
    """
    drawn = np.random.default_rng(RESAMPLE_SEED).integers(0, new.size, (RESAMPLES, new.size))
    low, high = np.percentile(np.median(new[drawn], axis=1) - np.median(old[drawn], axis=1), [2.5, 97.5])
    return float(np.median(new) - np.median(old)), float(low), float(high)


def f1_difference(new: np.ndarray, old: np.ndarray) -> tuple[float, float, float]:
    """The pooled F1 of the new version minus that of the old one, with its 95% interval. One row (pairs, marked, true) per recording, drawn as above."""

    def pooled(counts: np.ndarray) -> np.ndarray:
        total = counts.sum(axis=-2)
        return 2 * total[..., 0] / (total[..., 1] + total[..., 2])

    drawn = np.random.default_rng(RESAMPLE_SEED).integers(0, len(new), (RESAMPLES, len(new)))
    low, high = np.percentile(pooled(new[drawn]) - pooled(old[drawn]), [2.5, 97.5])
    return float(pooled(new) - pooled(old)), float(low), float(high)


def is_better(new_madi: np.ndarray, new: dict[str, float], old_madi: np.ndarray, old: dict[str, float]) -> bool:
    """Part 2 of the rules. The MADI of each recording and the totals, held out and not rounded."""
    difference, _low, high = madi_difference(new_madi, old_madi)
    return (
        difference < 0
        and high < 0
        and all(new[name] >= old[name] for name in ("falls_f1", "accelerations_f1", "long_matched"))
        and new["long_unmatched"] < old["long_unmatched"]
    )


def measure() -> dict[str, Any]:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        recordings = list(pool.map(events_of, experts()))
    result: dict[str, Any] = {}
    for who in (SITE, *methods()):
        result[who] = {sort: score(recordings, who, sort, match) for sort in ("falls", "accelerations")}
        result[who] |= {f"{sort}_strict": score(recordings, who, sort, pair) for sort in ("falls", "accelerations")}
        result[who]["long"] = score(recordings, who, "long", match)
    return result


def save(part_name: str, result: dict[str, Any]) -> None:
    """Keep the other half of the file, which the other script writes."""
    saved = json.loads(OUT.read_text()) if OUT.is_file() else {}
    saved |= {"recordings": FILES, part_name: result}
    OUT.write_text(json.dumps(saved, indent=1, sort_keys=True) + "\n")


NAMES = {
    "WMFB": "WMFB (Boudet)", "A": "Ayres-de-Campos", "C": "Cazares", "H": "Houzé", "J": "Jimenez", "L": "Lu", "MD": "Maeda",
    "MG": "Mongelli", "MT": "Mantel", "P": "Pardey", "T": "Taylor", "W": "Wróbel",
}


def table_rows(saved: dict[str, Any]) -> list[str]:
    """The table of web/results.html, the lowest MADI first. A test compares the two."""
    rows = []
    for who, base in sorted(saved["baseline"].items(), key=lambda row: (row[1]["madi"], row[0])):
        short, _, kind = who.partition("_")
        name = f"<strong>{SITE}</strong>" if who == SITE else NAMES[short] + {"orig": ", own events", "std": ""}[kind]
        r = saved["events"][who]
        cells = [f"{base['madi']:.2f}%", *(f"{r[sort]['f1']:.3f}" for sort in ("falls", "falls_strict", "accelerations", "accelerations_strict")), str(r["long"]["marked"])]
        rows.append(f'<tr><th scope="row">{name}</th>' + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return rows


def main() -> None:
    result = measure()
    save("events", result)
    print(f"{'':<12}{'falls: found/marked/experts':<30}{'F1':<7}{'strict':<8}{'accelerations':<20}{'F1':<7}{'strict':<8}over 3 min: marked/experts")
    for who, r in sorted(result.items(), key=lambda row: -row[1]["falls"]["f1"]):
        falls, rises = ("{found}/{marked}/{experts}".format(**r[sort]) for sort in ("falls", "accelerations"))
        print(f"{who:<12}{falls:<30}{r['falls']['f1']:<7}{r['falls_strict']['f1']:<8}{rises:<20}{r['accelerations']['f1']:<7}{r['accelerations_strict']['f1']:<8}{r['long']['marked']}/{r['long']['experts']}")


if __name__ == "__main__":
    main()
