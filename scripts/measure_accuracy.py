"""Score the display measurements on invented traces, by docs/accuracy_rules.md, second test.

    PYTHONPATH=. python scripts/measure_accuracy.py

Writes docs/accuracy.json and prints the tables of web/results.html. Research only, not for clinical use.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from typing import Any

import numpy as np

from ctg.config import repo_root
from scripts.invented_traces import SEEDS, SETS, Trace, invent
from scripts.matching import pair
from viewer.hour import SPANS, read_hour

OUT = repo_root() / "docs" / "accuracy.json"
FIRST = repo_root() / "docs" / "accuracy_first.json"  # the first test, with its own traces, rules and matching
FROZEN = ("measure.py", "hour.py")
PER_SET = 50
SORTS = {"falls": "Decelerations", "accelerations": "Accelerations", "contractions": "Contractions"}
NAMES = {"clean": "Clean", "noisy": "Noisy", "gaps": "Gaps", "hard": "Hard", "low": "Low variability"}
KINDS = ("quick", "short", "slow", "slow, after the peak", "shallow", "prolonged")
KIND_WORDS = {"quick": "Quick", "short": "Short and deep", "slow": "Slow, lowest at the peak", "slow, after the peak": "Slow, lowest after the peak", "shallow": "Shallow, 11 to 14 bpm", "prolonged": "Longer than 3 minutes"}
LOW_KINDS = {"variability_low", "variability_30", "variability_columns"}
TIMING_SECONDS = 15


def checksums() -> dict[str, str]:
    return {name: hashlib.sha256((repo_root() / "viewer" / name).read_bytes()).hexdigest() for name in FROZEN}


def true_lag(trace: Trace, start: int, end: int) -> float:
    """Seconds from the nearest true peak of a contraction to the lowest point of the invented curve."""
    low = start + int(np.argmin(trace.curve[start:end]))
    return min((low - (a + b) / 2 for a, b in trace.contractions), key=abs)


def score(job: tuple[str, int, int], read: Callable[..., dict[str, Any]] = read_hour) -> dict[str, Any]:
    trace = invent(*job)
    data = read(trace.fhr, trace.uc, trace.fs, trace.fhr.size)
    seen = (trace.fhr.reshape(-1, trace.fs) > 0).any(axis=1)
    counted = [span for span, column in zip(SPANS, data["columns"], strict=True) if column["contractions"] is not None]

    def in_counted(start: float) -> bool:
        return any(first <= start < last for first, last in counted)

    falls = [fall for fall in trace.falls if seen[fall[0] : fall[1]].mean() > 0.5]
    true = {
        "falls": [(a, b) for a, b, _kind in falls],
        "accelerations": [(a, b) for a, b in trace.accelerations if seen[a:b].mean() > 0.5],
        "contractions": [(a, b) for a, b in trace.contractions if in_counted(a)],
    }
    marks = {
        "falls": [m for m in data["marks"] if m["kind"] in ("fall", "shallow")],
        **{sort: [m for m in data["marks"] if m["kind"] == sort.rstrip("s")] for sort in ("accelerations", "contractions")},
    }
    result: dict[str, Any] = {"columns": len(SPANS), "columns_counted": len(counted)}
    for sort, events in true.items():
        found = [(m["start"], m["end"]) for m in marks[sort]]
        pairs = pair(events, found)
        result[sort] = {
            "true": len(events),
            "found": len(pairs),
            "invented": len(found) - len(pairs),
            "lengths": [(found[j][1] - found[j][0]) - (events[i][1] - events[i][0]) for i, j in pairs],
        }
        if sort == "falls":
            paired = {i: j for i, j in pairs}
            result["kinds"] = [(kind, i in paired) for i, (_a, _b, kind) in enumerate(falls)]
            result["timing"] = [
                None if marks["falls"][j]["lag"] is None else abs(marks["falls"][j]["lag"] - true_lag(trace, *events[i]))
                for i, j in pairs
                if falls[i][2].startswith("slow")
            ]
            near = ["near_gap" in mark for mark in marks["falls"]]
            result["near_gap"] = (sum(near[j] for j in paired.values()), sum(near) - sum(near[j] for j in paired.values()))
    line = data["trace"]["baseline"]
    result["baseline"] = [abs(v - float(trace.baseline[10 * k])) for k, v in enumerate(line) if v is not None]
    said = {alert["kind"] for alert in data["alerts"]} & LOW_KINDS
    built = 0 if trace.low is None else (trace.low[1] - trace.low[0]) / 60
    result["low"] = (bool(said), bool(built) and ("variability_low" if built > 50 else "variability_30") in said)
    return result


def _lengths(rows: list[dict[str, Any]], sort: str) -> dict[str, float | None]:
    off = np.array([value for row in rows for value in row[sort]["lengths"]])
    if not off.size:
        return {"length_seconds": None, "length_signed": None}
    return {"length_seconds": round(float(np.median(np.abs(off))), 1), "length_signed": round(float(np.median(off)), 1)}


def measure(seeds: int = SEEDS, per_set: int = PER_SET, read: Callable[..., dict[str, Any]] = read_hour) -> dict[str, Any]:
    jobs = [(name, number, seeds) for name in SETS for number in range(per_set)]
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        scores = list(pool.map(partial(score, read=read), jobs, chunksize=5))
    report: dict[str, Any] = {"rules": checksums(), "seeds": seeds}
    for name in SETS:
        rows = [row for (some, _number, _seeds), row in zip(jobs, scores, strict=True) if some == name]
        here: dict[str, Any] = {}
        for sort in SORTS:
            total = {key: sum(row[sort][key] for row in rows) for key in ("true", "found", "invented")}
            here[sort] = {**total, "missed": total["true"] - total["found"], **_lengths(rows, sort)}
        here["kinds"] = {
            kind: {"true": sum(k == kind for row in rows for k, _ok in row["kinds"]), "found": sum(k == kind and ok for row in rows for k, ok in row["kinds"])}
            for kind in KINDS
        }
        away = np.array([value for row in rows for value in row["baseline"]])
        here["baseline"] = {"middle_bpm": round(float(np.median(away)), 1), "within_5_percent": round(100 * float((away <= 5).mean()))}
        lags = [value for row in rows for value in row["timing"]]
        clear = np.array([value for value in lags if value is not None])
        here["timing"] = {
            "falls": len(lags),
            "not_clear": len(lags) - clear.size,
            "middle_seconds": round(float(np.median(clear)), 1) if clear.size else None,
            "within_15_percent": round(100 * float((clear <= TIMING_SECONDS).mean())) if clear.size else None,
        }
        here["near_gap"] = {key: sum(row["near_gap"][k] for row in rows) for k, key in enumerate(("found", "invented"))}
        here["low"] = {"traces": len(rows), "alert": sum(row["low"][0] for row in rows), "right_label": sum(row["low"][1] for row in rows)}
        here["columns_counted"], here["columns"] = (sum(row[key] for row in rows) for key in ("columns_counted", "columns"))
        report[name] = here
    return report


def _row(label: str, cells: list[Any]) -> str:
    return f'<tr><th scope="row">{label}</th>' + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def table_rows(report: dict[str, Any]) -> list[str]:
    """The rows of the tables of the second test on the results page."""
    rows = []
    for sort, words in SORTS.items():
        for name in SETS:
            r = report[name][sort]
            if r["true"] or r["invented"]:
                off = "" if r["length_seconds"] is None else f"{r['length_seconds']} s ({r['length_signed']:+} s)".replace("-", "−")
                rows.append(_row(f"{words}, {NAMES[name].lower()}", [r["true"], r["found"], r["missed"], r["invented"], off]))

    def across(label: str, words: Any) -> None:
        rows.append(_row(label, [words(report[name]) for name in SETS]))

    for kind in KINDS:
        across(KIND_WORDS[kind], lambda r, kind=kind: f"{r['kinds'][kind]['found']} of {r['kinds'][kind]['true']}" if r["kinds"][kind]["true"] else "none built")
    across("Timing not clear", lambda r: f"{r['timing']['not_clear']} of {r['timing']['falls']}")
    across("Middle difference in timing", lambda r: f"{r['timing']['middle_seconds']} s")
    across("Timing within 15 seconds", lambda r: f"{r['timing']['within_15_percent']}%")
    across("Found falls marked near missing signal", lambda r: f"{r['near_gap']['found']} of {r['falls']['found']}")
    across("Invented falls marked near missing signal", lambda r: f"{r['near_gap']['invented']} of {r['falls']['invented']}")
    across("Middle difference of the baseline", lambda r: f"{r['baseline']['middle_bpm']} bpm")
    across("Baseline within 5 bpm", lambda r: f"{r['baseline']['within_5_percent']}%")
    across("Traces with an alert for low variability", lambda r: f"{r['low']['alert']} of {r['low']['traces']}")
    return rows


def main() -> None:
    report = measure()
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    print("\n".join(table_rows(report)))


if __name__ == "__main__":
    main()
