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
from scripts.invented_traces import SETS, invent
from scripts.matching import pair
from viewer.hour import SPANS, read_hour

OUT = repo_root() / "docs" / "accuracy.json"
PER_SET = 50
SORTS = {"falls": "Decelerations", "accelerations": "Accelerations", "contractions": "Contractions"}
NAMES = {"clean": "Clean", "noisy": "Noisy", "gaps": "Gaps", "hard": "Hard"}
TYPES = ("variable", "early", "late", "prolonged")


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
    marks["falls"] = [m for m in data["marks"] if m["kind"] not in ("acceleration", "contraction")]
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
            result["types"] = [(types[i], marks["falls"][j]["kind"]) for i, j in pairs]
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
    return rows


def main() -> None:
    report = measure()
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    print("\n".join(table_rows(report)))


if __name__ == "__main__":
    main()
