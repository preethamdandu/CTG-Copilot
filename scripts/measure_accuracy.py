"""Score the display measurements on invented traces, by docs/accuracy_rules.md.

    PYTHONPATH=. python scripts/measure_accuracy.py

Writes docs/accuracy.json and prints the table of web/results.html. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from ctg.config import repo_root
from ctg.features import ABRUPT_SECONDS, NADIR_ALIGN_SECONDS, usable_uc_mask
from ctg.preprocess import fill_short_gaps
from scripts.invented_traces import SETS, Trace, invent
from scripts.matching import pair
from viewer import measure as rules
from viewer.hour import SPANS, read_hour

OUT = repo_root() / "docs" / "accuracy.json"
PER_SET = 50
SORTS = {"falls": "Decelerations", "accelerations": "Accelerations", "contractions": "Contractions"}
NAMES = {"clean": "Clean", "noisy": "Noisy", "gaps": "Gaps", "hard": "Hard"}
TYPES = ("variable", "early", "late", "prolonged")

TIMING_SECONDS = 15


# The site named the type of a fall until 2026-12-29. The rule is kept only to show why that stopped.
def fall_kind(fall: rules.Fall, contractions: list[rules.Contraction], separable: bool) -> str:
    if fall.seconds > rules.PROLONGED_SECONDS:
        return "prolonged"
    if fall.first_low - fall.start < ABRUPT_SECONDS:
        return "variable"
    near = [c for c in contractions if rules._near(c, fall)]
    if not separable or not near:
        return "unclear"
    lag = fall.low - min(near, key=lambda c: abs(c.peak - fall.low)).peak
    if abs(lag) <= NADIR_ALIGN_SECONDS:
        return "early"
    return "late" if lag > 0 else "unclear"


def retired_types(trace: Trace) -> list[str]:
    """The type that the site gave to each fall, in order of time."""
    rate = fill_short_gaps(trace.fhr, fs=trace.fs)
    line = rules.baseline_line(rules.per_second(rate, trace.fs))
    line = np.interp(np.arange(rate.size) / trace.fs, np.arange(line.size) * rules.GRID_SECONDS, line)
    uc = np.where(usable_uc_mask(trace.uc, trace.fs), trace.uc, np.nan)
    contractions, separable = rules.find_contractions(rules.per_second(uc, trace.fs), SPANS)

    def clear(start: float) -> bool:
        return separable[min(int(start // SPANS[0][1]), len(SPANS) - 1)]

    contractions = [c for c in contractions if clear(c.start)]
    return [fall_kind(fall, contractions, clear(fall.start)) for fall in rules.find_falls(rate, line, trace.fs)]


def true_lag(trace: Trace, start: int, end: int) -> float:
    """Seconds from the nearest true peak of a contraction to the lowest point of the invented curve."""
    low = start + int(np.argmin(trace.curve[start:end]))
    return min((low - (a + b) / 2 for a, b in trace.contractions), key=abs)


def score(job: tuple[str, int]) -> dict[str, Any]:
    trace = invent(*job)
    data = read_hour(trace.fhr, trace.uc, trace.fs, trace.fhr.size)
    seen = (trace.fhr.reshape(-1, trace.fs) > 0).any(axis=1)
    counted = [span for span, column in zip(SPANS, data["columns"], strict=True) if column["contractions"] is not None]

    def in_counted(start: float) -> bool:
        return any(first <= start < last for first, last in counted)

    true = {
        "falls": [(a, b) for a, b, _kind in trace.falls if seen[a:b].mean() > 0.5],
        "accelerations": [(a, b) for a, b in trace.accelerations if seen[a:b].mean() > 0.5],
        "contractions": [(a, b) for a, b in trace.contractions if in_counted(a)],
    }
    types = [kind for a, b, kind in trace.falls if seen[a:b].mean() > 0.5]
    marks = {sort: [m for m in data["marks"] if m["kind"] == sort.rstrip("s")] for sort in ("accelerations", "contractions")}
    marks["falls"] = [m for m in data["marks"] if m["kind"] == "fall"]
    result: dict[str, Any] = {"columns": len(SPANS), "columns_counted": len(counted)}
    for sort, events in true.items():
        found = [(m["start"], m["end"]) for m in marks[sort]]
        pairs = pair(events, found)
        result[sort] = {
            "true": len(events),
            "found": len(pairs),
            "invented": len(found) - len(pairs),
            "lengths": [abs((found[j][1] - found[j][0]) - (events[i][1] - events[i][0])) for i, j in pairs],
        }
        if sort == "falls":
            said = retired_types(trace)
            result["types"] = [(types[i], said[j]) for i, j in pairs]
            result["timing"] = [
                None if marks["falls"][j]["lag"] is None else abs(marks["falls"][j]["lag"] - true_lag(trace, *events[i]))
                for i, j in pairs
                if types[i] in ("early", "late")
            ]
            near = ["near_gap" in mark for mark in marks["falls"]]
            result["near_gap"] = (sum(near[j] for _i, j in pairs), sum(near) - sum(near[j] for _i, j in pairs))
    line = data["trace"]["baseline"]
    result["baseline"] = [abs(v - float(trace.baseline[10 * k])) for k, v in enumerate(line) if v is not None]
    return result


def measure() -> dict[str, Any]:
    jobs = [(name, number) for name in SETS for number in range(PER_SET)]
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        scores = list(pool.map(score, jobs, chunksize=5))
    report: dict[str, Any] = {}
    for name in SETS:
        rows = [row for (some, _number), row in zip(jobs, scores, strict=True) if some == name]
        here: dict[str, Any] = {}
        for sort in SORTS:
            total = {key: sum(row[sort][key] for row in rows) for key in ("true", "found", "invented")}
            lengths = [value for row in rows for value in row[sort]["lengths"]]
            here[sort] = {**total, "missed": total["true"] - total["found"], "length_seconds": round(float(np.median(lengths)), 1) if lengths else None}
        away = np.array([value for row in rows for value in row["baseline"]])
        here["baseline"] = {"middle_bpm": round(float(np.median(away)), 1), "within_5_percent": round(100 * float((away <= 5).mean()))}
        types = Counter(tuple(pairing) for row in rows for pairing in row["types"])
        here["types"] = {
            kind: {"found": sum(n for (true, _said), n in types.items() if true == kind), "right": types[kind, kind], "unclear": types[kind, "unclear"]}
            for kind in TYPES
        }
        lags = [value for row in rows for value in row["timing"]]
        clear = np.array([value for value in lags if value is not None])
        here["timing"] = {
            "falls": len(lags),
            "not_clear": len(lags) - clear.size,
            "middle_seconds": round(float(np.median(clear)), 1),
            "within_15_percent": round(100 * float((clear <= TIMING_SECONDS).mean())),
        }
        here["near_gap"] = {key: sum(row["near_gap"][k] for row in rows) for k, key in enumerate(("found", "invented"))}
        here["columns_counted"], here["columns"] = (sum(row[key] for row in rows) for key in ("columns_counted", "columns"))
        report[name] = here
    return report


def table_rows(report: dict[str, Any]) -> list[str]:
    """The rows of the two tables on the results page."""
    rows = []
    for sort, words in SORTS.items():
        for name in SETS:
            r = report[name][sort]
            rows.append(f'<tr><th scope="row">{words}, {NAMES[name].lower()}</th><td>{r["true"]}</td><td>{r["found"]}</td><td>{r["missed"]}</td><td>{r["invented"]}</td></tr>')
    for kind in TYPES:
        cells = "".join(f"<td>{report[name]['types'][kind]['right']} of {report[name]['types'][kind]['found']}</td>" for name in SETS)
        rows.append(f'<tr><th scope="row">{kind.capitalize()}</th>{cells}</tr>')
    for label, key, unit in (("Middle difference", "middle_bpm", " bpm"), ("Within 5 bpm", "within_5_percent", "%")):
        cells = "".join(f"<td>{report[name]['baseline'][key]}{unit}</td>" for name in SETS)
        rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    for label, words in (
        ("Timing not clear", lambda r: f"{r['timing']['not_clear']} of {r['timing']['falls']}"),
        ("Middle difference in timing", lambda r: f"{r['timing']['middle_seconds']} s"),
        ("Timing within 15 seconds", lambda r: f"{r['timing']['within_15_percent']}%"),
        ("True falls marked near missing signal", lambda r: f"{r['near_gap']['found']} of {r['falls']['found']}"),
        ("Invented falls marked near missing signal", lambda r: f"{r['near_gap']['invented']} of {r['falls']['invented']}"),
    ):
        rows.append(f'<tr><th scope="row">{label}</th>' + "".join(f"<td>{words(report[name])}</td>" for name in SETS) + "</tr>")
    return rows


def main() -> None:
    report = measure()
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    print("\n".join(table_rows(report)))


if __name__ == "__main__":
    main()
