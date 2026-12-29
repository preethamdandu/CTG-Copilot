"""Compare the files of several clinicians with each other and with the code, by docs/study_rules.md.

    PYTHONPATH=. python scripts/compare_marks.py first.json second.json ...

Prints counts and agreement. It does not say who is right. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import re
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

from ctg.config import repo_root
from scripts.matching import pair

FORMAT = "ctg-marks-1"
SORTS = ("falls", "contractions")
TYPES = ("early", "late", "variable", "prolonged", "other")
CHOSEN = "types"  # the types that a reader chose, by the start and end of the fall
CODE = "Code"
RECORDS = repo_root() / "web" / "records"
Marks = dict[str, Any]


def study_ids() -> list[str]:
    text = (repo_root() / "web" / "sets.js").read_text()
    return json.loads(re.search(r"const SETS = (.*);", text)[1])["study"]


def read_answers(path: Path) -> dict[str, Marks]:
    """The finished recordings of one file. Raises ValueError when the file is not an answer file."""
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("recordings"), dict):
        raise ValueError("not an answer file of the study page")
    known = set(study_ids())
    answers: dict[str, Marks] = {}
    for record_id, row in data["recordings"].items():
        if record_id not in known:
            raise ValueError("the file names a recording that is not in the study")
        marks: Marks = {sort: sorted((float(m[0]), float(m[1])) for m in row[sort]) for sort in SORTS}
        chosen = {(float(m[0]), float(m[1])): m[2] for m in row["falls"] if len(m) > 2}
        if set(chosen.values()) - set(TYPES):
            raise ValueError("a type is not one of the choices")
        if any(not 0 <= a < b <= 3600 for sort in SORTS for a, b in marks[sort]):
            raise ValueError("a mark lies outside the hour")
        if row["finished"] is True:
            answers[record_id] = marks | ({CHOSEN: chosen} if chosen else {})
    return answers


def code_marks(record_id: str) -> tuple[Marks, list[tuple[int, int]]]:
    """The marks of the code, and the parts of the hour in which it counts contractions."""
    text = (RECORDS / f"{record_id}.js").read_text()
    data = json.loads(text[text.index("(") + 1 : text.rindex(")")])
    marks: Marks = {"falls": [], "contractions": []}
    for mark in data["marks"]:
        if mark["kind"] in ("fall", "contraction"):
            marks["contractions" if mark["kind"] == "contraction" else "falls"].append((mark["start"], mark["end"]))
    counted = [(60 * (c["from"] + 60), 60 * (c["to"] + 60)) for c in data["columns"] if c["contractions"] is not None]
    return marks, counted


def compare(first: dict[str, Marks], second: dict[str, Marks] | None) -> dict[str, dict[str, Any]]:
    """Counts over the recordings that both finished. ``None`` compares with the code."""
    total: dict[str, dict[str, Any]] = {sort: {"first": 0, "second": 0, "pairs": 0} for sort in SORTS}
    types = {"pairs": 0, "same": 0}
    shared = [i for i in first if second is None or i in second]
    for record_id in shared:
        other, counted = code_marks(record_id) if second is None else (second[record_id], [(0, 3600)])
        for sort in SORTS:
            parts = counted if sort == "contractions" else [(0, 3600)]
            a, b = ([m for m in marks[sort] if any(x <= m[0] < y for x, y in parts)] for marks in (first[record_id], other))
            total[sort]["first"] += len(a)
            total[sort]["second"] += len(b)
            pairs = pair(a, b)
            total[sort]["pairs"] += len(pairs)
            if sort == "falls" and second is not None:  # the site names no type, so there is nothing of the code to compare
                both = [(first[record_id].get(CHOSEN, {}).get(a[i]), other.get(CHOSEN, {}).get(b[j])) for i, j in pairs]
                types["pairs"] += sum(None not in one for one in both)
                types["same"] += sum(None not in one and one[0] == one[1] for one in both)
    for row in total.values():
        both = row["first"] + row["second"]
        row["agreement"] = round(200 * row["pairs"] / both) if both else None
        row["recordings"] = len(shared)
    return total | ({} if second is None else {CHOSEN: types})


def report(readers: list[dict[str, Marks]]) -> list[tuple[str, str, str, dict[str, Any]]]:
    names = [f"Reader {k + 1}" for k in range(len(readers))]
    rows = []
    for (a, first), (b, second) in combinations(zip(names, readers, strict=True), 2):
        rows += [(a, b, sort, row) for sort, row in compare(first, second).items()]
    for name, reader in zip(names, readers, strict=True):
        rows += [(name, CODE, sort, row) for sort, row in compare(reader, None).items()]
    return rows


def main(paths: list[str]) -> None:
    if not paths:
        raise SystemExit(__doc__)
    readers = []
    for k, path in enumerate(paths, 1):
        try:
            readers.append(read_answers(Path(path)))
        except (ValueError, KeyError, TypeError) as error:
            raise SystemExit(f"File {k} cannot be used: {error}") from None
    print(f"{'Compared':<24}{'Marks':<14}{'Recordings':>11}{'First':>8}{'Second':>8}{'Pairs':>7}{'Agreement':>11}")
    for a, b, sort, row in report(readers):
        if sort == CHOSEN:
            if row["pairs"]:
                print(f"{f'{a} and {b}':<24}same type of fall: {row['same']} of {row['pairs']} pairs where both chose one")
            continue
        agreement = "none marked" if row["agreement"] is None else f"{row['agreement']}%"
        print(f"{f'{a} and {b}':<24}{sort:<14}{row['recordings']:>11}{row['first']:>8}{row['second']:>8}{row['pairs']:>7}{agreement:>11}")
    print("Agreement is not accuracy: it does not say who is right.")


if __name__ == "__main__":
    main(sys.argv[1:])
