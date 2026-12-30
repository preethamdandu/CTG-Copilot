"""Export the readings of a recording as the published methods are exported, for the blind test. Plan: docs/blind_test_plan.md.

    PYTHONPATH=. python scripts/blind_export.py check    # the 66 training recordings: export, read back, score, compare with the known results
    PYTHONPATH=. python scripts/blind_export.py blind    # the 90 recordings, once; refused unless the frozen files are public and unchanged

Two entries: the present code and version 5 (viewer/rises.py). Format of FHRMAdataset/analyses/*_std.mat: a 1 x n struct "data" with filename,
baseline (4 per second, the full recording), accelerations and decelerations (one row for each: start and end in minutes).
The exports go to data/external/, which git ignores. Research only, not for clinical use.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import loadmat, savemat

from ctg.config import repo_root
from scripts.expert_check import (
    FOLDER, FS, Event, clean_rate, events_of_lists, experts, f1, match, read_fhr, samples, seconds, site_reading, spans, window_edges,
)
from scripts.expert_madi import madi, scored_rate
from viewer import hour, rises

ROOT = repo_root()
SUMS = ROOT / "docs" / "blind_test_sha256.txt"
CHECK = ROOT / "docs" / "blind_export_check.json"
OUT = ROOT / "data" / "external" / "blind_test"
BLIND = ROOT / "data" / "external" / "fhrma_blind" / "FHRMAdataset" / "testdata"
BLIND_FILES = 90
READERS: dict[str, Callable[..., dict[str, Any]]] = {"present": hour.read_hour, "version5": rises.read_hour}
FILES = {"present": "CTGCopilot_present.mat", "version5": "CTGCopilot_version5.mat"}
KNOWN = {"present": {"madi": 11.70, "falls": 0.708, "accelerations": 0.465}, "version5": {"madi": 11.70, "falls": 0.708, "accelerations": 0.616}}
# Every file of this repository that the export runs. A test compares this list with what Python loads.
FROZEN = (
    "ctg/__init__.py", "ctg/config.py", "ctg/features.py", "ctg/figo.py", "ctg/preprocess.py", "ctg/sealed.py", "ctg/window.py",
    "scripts/blind_export.py", "scripts/expert_check.py", "scripts/expert_madi.py", "scripts/matching.py", "viewer/__init__.py", "viewer/display.py", "viewer/hour.py",
    "viewer/measure.py", "viewer/rises.py",
)
ROUNDED = 1 / 60  # minutes. The site shows whole seconds, rounded outwards, so two neighbours can share one second
FIELDS = ("baseline", "accelerations", "decelerations", "filename")
HEADER = b"MATLAB 5.0 MAT-file, CTG Copilot blind test".ljust(116)  # instead of the date, so that the same export has the same checksum


def join(events: list[Event], edges: list[float]) -> list[Event]:
    """One event where the edge between two one-hour windows cut it: the first part ends at the edge and the second begins there."""
    joined: list[Event] = []
    for start, end in sorted(events):
        if joined and start in edges and joined[-1][1] == start:
            joined[-1] = (joined[-1][0], end)
        else:
            joined.append((start, end))
    return joined


def fill(line: np.ndarray) -> np.ndarray:
    """A number for every sample. The site draws no baseline in long gaps; there it is a straight line between its neighbours."""
    known = np.flatnonzero(np.isfinite(line))
    if not known.size:
        raise ValueError("no baseline in the whole recording")
    return np.interp(np.arange(line.size), known, line[known])


def export(name: str, raw: np.ndarray, uc: np.ndarray, unreliable: np.ndarray, read: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    line, events = site_reading(clean_rate(raw, unreliable), uc, read)
    edges, length = window_edges(raw.size), raw.size / FS

    def rows(some: list[Event]) -> np.ndarray:
        kept = [(max(0.0, a), min(length, b)) for a, b in join(some, edges)]
        return np.array(kept, dtype=float).reshape(-1, 2) / 60

    return {"filename": name, "baseline": fill(line)[None], "accelerations": rows(events["accelerations"]), "decelerations": rows(events["falls"])}


def write(path: Path, entries: list[dict[str, Any]]) -> None:
    data = np.empty((1, len(entries)), dtype=[(field, "O") for field in FIELDS])
    for k, entry in enumerate(entries):
        for field in FIELDS:
            data[0, k][field] = entry[field]
    held = io.BytesIO()
    savemat(held, {"data": data}, do_compression=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(HEADER + held.getvalue()[len(HEADER) :])


def read_back(path: Path) -> dict[str, dict[str, Any]]:
    data = loadmat(path, squeeze_me=True, struct_as_record=False, variable_names=["data"])["data"]
    return {str(r.filename): {"baseline": np.asarray(r.baseline, dtype=float), "accelerations": spans(r.accelerations), "decelerations": spans(r.decelerations)} for r in np.atleast_1d(data)}


def problems(found: dict[str, dict[str, Any]], lengths: dict[str, int]) -> list[str]:
    """What is wrong with the form of an export: names, lengths, numbers. Says nothing about the readings."""
    wrong = [] if list(found) == sorted(lengths) else ["the file names are not the expected ones"]
    for name in sorted(set(found) & set(lengths)):
        entry, size = found[name], lengths[name]
        if entry["baseline"].shape != (size,):
            wrong.append(f"{name}: length of the baseline")
        if not np.isfinite(entry["baseline"]).all() or not ((entry["baseline"] >= 50) & (entry["baseline"] <= 220)).all():
            wrong.append(f"{name}: a baseline value is not valid")
        for sort in ("accelerations", "decelerations"):
            part = entry[sort]
            fine = np.isfinite(part).all() and (part >= 0).all() and (part <= size / FS / 60 + 1e-9).all() and (part[:, 0] < part[:, 1]).all() and (part[1:, 0] >= part[:-1, 1] - ROUNDED - 1e-9).all()
            if not fine:
                wrong.append(f"{name}: a time of the {sort} is not valid")
    return wrong


def _entry(job: tuple[str, Path, np.ndarray, bool]) -> tuple[str, str, dict[str, Any], int]:
    who, path, unreliable, blind_file = job
    try:
        raw, uc = (samples if blind_file else read_fhr)(path)
        return who, path.name, export(path.name, raw, uc, unreliable, READERS[who]), raw.size
    except Exception as error:
        raise RuntimeError(f"{who}, {path.name}: {type(error).__name__}: {error}") from error


def run(folder: Path, unreliable: dict[str, np.ndarray], out: Path, blind_files: bool = False) -> dict[str, list[str]]:
    """Write one file for each entry. Gives what is wrong with their form."""
    os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
    jobs = [(who, folder / name, parts, blind_files) for who in READERS for name, parts in sorted(unreliable.items())]
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        rows = list(pool.map(_entry, jobs))
    lengths = {name: size for _who, name, _entry_, size in rows}
    for who, file in FILES.items():
        write(out / file, [entry for one, _name, entry, _size in rows if one == who])
    return {who: problems(read_back(out / file), lengths) for who, file in FILES.items()}


# ---- the check on the 66


def _nearest(minutes: np.ndarray) -> list[Event]:
    """Seconds, to the quarter of a second of a sample."""
    return [(round(60 * FS * a) / FS, round(60 * FS * b) / FS) for a, b in minutes]


def score(path: Path, all_events: bool = False) -> dict[str, float]:
    """Of an export of the 66, as in docs/expert_check_rules.md. ``all_events``: also those that touch the edge between two windows."""
    found, values, counts = read_back(path), [], {"falls": np.zeros(3, int), "accelerations": np.zeros(3, int)}
    for expert in experts():
        raw, _uc = read_fhr(FOLDER / "traindata" / expert.name)
        rate, mine = clean_rate(raw, expert.unreliable), found[expert.name]
        values.append(100 * madi(scored_rate(raw, expert), expert.baseline, mine["baseline"]))
        lists = [{"falls": _nearest(mine["decelerations"]), "accelerations": _nearest(mine["accelerations"])}, {"falls": seconds(expert.falls), "accelerations": seconds(expert.accelerations)}]
        ours, theirs = (events_of_lists(some, rate, expert.not_to_analyse, edges=not all_events) for some in lists)
        for sort, total in counts.items():
            total += [len(match(ours[sort], theirs[sort])), len(ours[sort]), len(theirs[sort])]
    return {"madi": float(np.median(values)), **{sort: f1(*(int(n) for n in total)) for sort, total in counts.items()}, **{f"{sort}_counts": total.tolist() for sort, total in counts.items()}}


def joined_events() -> dict[str, Any]:
    """What the export changes in the readings of the 66: totals."""
    result: dict[str, Any] = {}
    for who, read in READERS.items():
        total = {"falls_joined": 0, "accelerations_joined": 0, "cut_at_the_ends": 0, "samples_without_baseline_percent": 0.0}
        missing = size = 0
        for expert in experts():
            raw, uc = read_fhr(FOLDER / "traindata" / expert.name)
            line, events = site_reading(clean_rate(raw, expert.unreliable), uc, read)
            for sort in ("falls", "accelerations"):
                total[f"{sort}_joined"] += len(events[sort]) - len(join(events[sort], window_edges(raw.size)))
                total["cut_at_the_ends"] += sum(a < 0 or b > raw.size / FS for a, b in events[sort])
            missing, size = missing + int(np.isnan(line).sum()), size + line.size
        result[who] = total | {"samples_without_baseline_percent": round(100 * missing / size, 2)}
    return result


def frozen_setting() -> dict[str, Any]:
    """Accelerations of version 5 on the 66 by the earlier program (scripts/expert_versions.py), with its one frozen setting. The known 0.616 is held out:
    each fold was scored with the setting chosen on the others, and one fold had chosen another setting."""
    from scripts import expert_versions as ev

    rows = ev.run(ev.read_all, [(e, [ev.PRESENT], [ev.PRESENT], [rises.RISES], None) for e in experts()])
    counts = np.sum([row["present"]["rises"][ev.key(rises.RISES)] for row in rows], axis=0)
    chosen = [some[2] for some in json.loads(ev.OUT.read_text())["5"]["chosen"]]
    return {"accelerations": f1(*(int(n) for n in counts)), "accelerations_counts": counts.tolist(), "folds_with_this_setting": chosen.count(ev.key(rises.RISES)), "folds": len(chosen)}


def matches(result: dict[str, float], known: dict[str, float]) -> bool:
    return round(result["madi"], 2) == known["madi"] and all(round(result[sort], 3) == known[sort] for sort in ("falls", "accelerations"))


def check() -> bool:
    out = OUT / "check_66"
    wrong = run(FOLDER / "traindata", {e.name: e.unreliable for e in experts()}, out)
    jobs = [(out / file, every) for file in FILES.values() for every in (False, True)]
    with ProcessPoolExecutor(max_workers=5) as pool:
        changes = pool.submit(joined_events)
        scores = list(pool.map(score, *zip(*jobs, strict=True)))
        result: dict[str, Any] = {}
        for k, who in enumerate(FILES):
            fair, every = scores[2 * k], scores[2 * k + 1]
            result[who] = {"scored": fair, "known": KNOWN[who], "matches": matches(fair, KNOWN[who]), "with_events_at_window_edges": every, "form": wrong[who]} | changes.result()[who]
    result["version5"]["earlier_program_with_the_frozen_setting"] = frozen_setting()
    CHECK.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    return all(r["matches"] and not r["form"] for r in result.values())


# ---- the one blind run


def sums() -> str:
    return "".join(f"{hashlib.sha256((ROOT / name).read_bytes()).hexdigest()}  {name}\n" for name in FROZEN)


def refuse_unless_public() -> None:
    """The plan and the frozen files must be those on GitHub, and nothing may have been exported before."""
    if SUMS.read_text() != sums():
        raise PermissionError("a frozen file has changed")
    git = ["git", "-C", str(ROOT)]
    subprocess.run([*git, "fetch", "-q", "origin", "main"], check=True)
    names = [*FROZEN, "docs/blind_test_sha256.txt", "docs/blind_export_check.json", "docs/blind_test_plan.md"]
    if subprocess.run([*git, "diff", "--quiet", "origin/main", "--", *names], check=False).returncode or any(
        subprocess.run([*git, "cat-file", "-e", f"origin/main:{name}"], check=False, capture_output=True).returncode for name in names
    ):
        raise PermissionError("the plan or a frozen file is not public")
    if any((OUT / file).exists() for file in FILES.values()):
        raise PermissionError("the blind export exists already; it is made once")


def blind_unreliable() -> dict[str, np.ndarray]:
    """Of the 90 files, only the name and the parts of unreliable signal, which the dataset gives as an input. Nothing else of them is used."""
    data = loadmat(FOLDER / "analyses" / "expertAnalyses.mat", squeeze_me=True, struct_as_record=False, variable_names=["data"])["data"]
    return {str(row.filename): spans(row.unreliableSignal) for row in data if str(row.filename).startswith("test")}


def blind() -> bool:
    refuse_unless_public()
    unreliable = blind_unreliable()
    there = sorted(path.name for path in BLIND.glob("*.fhr"))
    if len(there) != BLIND_FILES or there != sorted(unreliable):
        raise ValueError("the 90 files and their names do not agree")
    wrong = run(BLIND, unreliable, OUT, blind_files=True)
    for who, file in FILES.items():
        path = OUT / file
        print(file, "recordings:", len(read_back(path)), "problems of form:", wrong[who] or "none")
        print(hashlib.sha256(path.read_bytes()).hexdigest(), path)
    return not any(wrong.values())


if __name__ == "__main__":
    if sys.argv[1:] == ["sums"]:
        SUMS.write_text(sums())
    elif sys.argv[1:] in (["check"], ["blind"]):
        sys.exit(0 if {"check": check, "blind": blind}[sys.argv[1]]() else 1)
    else:
        sys.exit(__doc__)
