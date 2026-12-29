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

import numpy as np

from ctg.config import repo_root
from scripts.matching import pair

FORMAT, OLD_FORMAT = "ctg-study-2", "ctg-marks-1"
READER = re.compile(r"[A-HJ-NP-Z2-9]{6}")
SORTS = ("falls", "contractions")
TYPES = ("early", "late", "variable", "prolonged", "other")
CANNOT = "cannot assess"
CHOICES = {
    "falls_seen": ("marked", "none", CANNOT),
    "contractions_seen": ("marked", "none", CANNOT),
    "variability": ("below", "inside", "above", CANNOT),
    "impression": ("normal", "suspicious", "pathological", CANNOT),
}
ABOUT = {"role": ("obstetrician", "obstetrician in training", "midwife", "other"), "years": ("under 5", "5 to 15", "over 15")}
QUESTIONS = ("baseline", "variability", "impression", "types")
BASELINE_BPM = 5
WINDOW_SECONDS = 600
CODE = "Code"
RECORDS = repo_root() / "web" / "records"


def _sets() -> dict[str, list[Any]]:
    text = (repo_root() / "web" / "sets.js").read_text()
    return json.loads(re.search(r"const SETS = (.*);", text)[1])


SETS = _sets()
WINDOWS = {str(k): start for k, start in enumerate(SETS["windows"], 1)}


def _read_row(place: str, row: dict[str, Any]) -> dict[str, Any]:
    """The answers of one recording. Raises ValueError when one of them cannot be from the study page."""
    first = WINDOWS[place]
    read: dict[str, Any] = {"types": {}}
    for sort in SORTS:
        read[sort] = sorted((float(m[0]), float(m[1])) for m in row[sort])
        if any(not (first <= a < first + WINDOW_SECONDS and a < b <= 3600) for a, b in read[sort]):
            raise ValueError("a mark does not start in its window")
        if (row[f"{sort}_seen"] == "marked") != bool(read[sort]):
            raise ValueError("the marks do not fit the answer beside them")
    for mark in row["falls"]:
        if len(mark) > 2:
            if mark[2] not in TYPES:
                raise ValueError("a type is not one of the choices")
            read["types"][float(mark[0]), float(mark[1])] = mark[2]
    unasked = row["falls_seen"] == CANNOT  # then there is no question about baseline and variability
    for name, choices in CHOICES.items():
        if row[name] not in choices and not (unasked and name == "variability" and row[name] == ""):
            raise ValueError(f"the answer about {name.replace('_', ' ')} is not one of the choices")
        read[name] = row[name]
    value = row["baseline"]
    if not (value == CANNOT or (unasked and value == "") or (isinstance(value, int) and 40 <= value <= 240)):
        raise ValueError("a baseline is not a number from 40 to 240")
    return read | {"baseline": value}


def read_answers(path: Path) -> dict[str, Any]:
    """The reader code and the finished recordings of one file. Raises ValueError with the reason when it cannot be used."""
    try:
        data = json.loads(path.read_text())
    except ValueError:
        raise ValueError("it is not an answer file of the study page") from None
    if isinstance(data, dict) and data.get("format") == OLD_FORMAT:
        raise ValueError("it is from an older version of the study, which asked for the whole hour. It cannot be compared with the present one")
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("recordings"), dict):
        raise ValueError("it is not an answer file of the study page")
    if not READER.fullmatch(str(data.get("reader"))):
        raise ValueError("it has no valid reader code")
    if any(data.get(name) not in ("", *choices) for name, choices in ABOUT.items()):
        raise ValueError("the role or the experience is not one of the choices")
    if set(data["recordings"]) - set(WINDOWS):
        raise ValueError("it names a recording that is not in the study")
    done = {place: row for place, row in data["recordings"].items() if row["finished"] is True}
    return {"reader": data["reader"], "recordings": {place: _read_row(place, row) for place, row in done.items()}}


def code_answers(place: str) -> dict[str, Any]:
    """The marks of the code, with those that cross the start of the window, and its column of the table."""
    text = (RECORDS / f"{SETS['study'][int(place) - 1]}.js").read_text()
    data = json.loads(text[text.index("(") + 1 : text.rindex(")")])
    first = WINDOWS[place]
    marks = [m for m in data["marks"] if m["kind"] != "acceleration" and m["start"] < first + WINDOW_SECONDS and m["end"] > first]
    column = data["columns"][first // WINDOW_SECONDS]
    falls = [(m["start"], m["end"]) for m in marks if m["kind"] != "contraction"]
    assessed = column["decelerations"] is not None
    ranges = {"inside": "inside", "outside, low": "below", "outside, high": "above"}
    return {
        "falls": falls,
        "contractions": [(m["start"], m["end"]) for m in marks if m["kind"] == "contraction"],
        "falls_seen": "marked" if assessed else CANNOT,
        "contractions_seen": "marked",
        "contractions_counted": column["contractions"] is not None,
        "baseline": CANNOT if column["baseline"] is None else column["baseline"],
        "variability": ranges.get(column["variability_range"], CANNOT),
        "types": {},
    }


def _one(place: str, a: dict[str, Any], b: dict[str, Any], with_code: bool) -> dict[str, Any]:
    """One recording: what both marked, the pairs, and whether the answers are the same (None: not compared)."""
    first = WINDOWS[place]
    result: dict[str, Any] = {}
    for sort in SORTS:
        if with_code and sort == "contractions" and not b["contractions_counted"]:
            result[sort] = {"left_out": len(a[sort])}
        elif CANNOT in (a[f"{sort}_seen"], b[f"{sort}_seen"]):
            result[sort] = None
        else:
            pairs = pair(a[sort], b[sort])
            partners = {j for _i, j in pairs}
            second = sum(j in partners or start >= first for j, (start, _end) in enumerate(b[sort]))
            result[sort] = {"first": len(a[sort]), "second": second, "pairs": [(a[sort][i], b[sort][j]) for i, j in pairs]}
    numbers = [row["baseline"] for row in (a, b)]
    result["baseline"] = None if any(isinstance(v, str) for v in numbers) else abs(numbers[0] - numbers[1]) <= BASELINE_BPM
    for name in ("variability", *(() if with_code else ("impression",))):
        said = {a[name], b[name]}
        result[name] = None if said & {"", CANNOT} else len(said) == 1
    if not with_code and result["falls"]:
        chosen = [(a["types"].get(x), b["types"].get(y)) for x, y in result["falls"]["pairs"]]
        result["types"] = [one == two for one, two in chosen if one and two]
    return result


def _differences(pairs: list[Any]) -> dict[str, int | None]:
    """First minus second, in seconds: the middle difference and the middle size of it."""
    if not pairs:
        return dict.fromkeys(("start", "start_size", "length", "length_size"))
    start = np.array([a[0] - b[0] for a, b in pairs])
    length = np.array([(a[1] - a[0]) - (b[1] - b[0]) for a, b in pairs])
    return {
        "start": round(float(np.median(start))), "start_size": round(float(np.median(np.abs(start)))),
        "length": round(float(np.median(length))), "length_size": round(float(np.median(np.abs(length)))),
    }


def compare(first: dict[str, Any], second: dict[str, Any] | None) -> dict[str, Any]:
    """Each recording that both finished, and the total. ``None`` compares with the code."""
    mine = first["recordings"]
    shared = sorted((p for p in mine if second is None or p in second["recordings"]), key=int)
    each = {p: _one(p, mine[p], code_answers(p) if second is None else second["recordings"][p], second is None) for p in shared}
    total: dict[str, Any] = {}
    for sort in SORTS:
        rows = [row[sort] for row in each.values()]
        used = [row for row in rows if row and "pairs" in row]
        pairs = [some for row in used for some in row["pairs"]]
        marked = [sum(row[side] for row in used) for side in ("first", "second")]
        total[sort] = {
            "recordings": len(used), "not_assessed": sum(row is None for row in rows),
            "first": marked[0], "second": marked[1], "pairs": len(pairs),
            "agreement": round(200 * len(pairs) / sum(marked)) if sum(marked) else None,
            "left_out": sum(row.get("left_out", 0) for row in rows if row), **_differences(pairs),
        }
    for name in QUESTIONS:
        if name == "types" or second is not None or name != "impression":
            answers = [v for row in each.values() for v in (row.get(name) if isinstance(row.get(name), list) else [row.get(name)]) if v is not None]
            if second is not None or name != "types":
                total[name] = {"same": sum(answers), "of": len(answers)}
    return {"each": each, "total": total}


def _cell(row: dict[str, Any] | None) -> str:
    if row is None:
        return "not assessed"
    return f"{row['left_out']} left out" if "left_out" in row else f"{row['first']} / {row['second']} / {len(row['pairs'])}"


def print_comparison(names: tuple[str, str], result: dict[str, Any]) -> None:
    total = result["total"]
    print(f"\n== {names[0]} and {names[1]} ==")
    print(f"{'Recording':<11}{'Falls':<16}{'Contractions':<16}{'Baseline':<11}{'Variability':<13}{'Impression' if 'impression' in total else ''}")
    said = {None: "-", True: "same", False: "different"}
    for place, row in result["each"].items():
        print(f"{place:<11}{_cell(row['falls']):<16}{_cell(row['contractions']):<16}{said[row['baseline']]:<11}{said[row['variability']]:<13}{said[row['impression']] if 'impression' in row else ''}")
    print("Falls and contractions: marks of the first / of the second / pairs.")
    for sort in SORTS:
        r = total[sort]
        agreement = "nothing marked" if r["agreement"] is None else f"agreement {r['agreement']}%"
        print(f"{sort.capitalize()}: {r['first']} and {r['second']} marks, {r['pairs']} pairs, {agreement}, in {r['recordings']} recordings. {r['not_assessed']} not assessed.")
        if r["pairs"]:
            print(f"  Difference in start: {r['start']:+} s (middle size {r['start_size']} s). Difference in length: {r['length']:+} s (middle size {r['length_size']} s).")
    if names[1] == CODE:
        print(f"  {total['contractions']['left_out']} contraction marks were left out because the code gave no count in that window.")
    for name, words in (("baseline", "Baseline within 5 bpm"), ("variability", "Same variability"), ("impression", "Same overall impression"), ("types", "Same type of fall")):
        if name in total and total[name]["of"]:
            print(f"{words}: {total[name]['same']} of {total[name]['of']}")


def main(paths: list[str]) -> None:
    if not paths:
        raise SystemExit(__doc__)
    readers: list[dict[str, Any]] = []
    for k, path in enumerate(paths, 1):
        try:
            read = read_answers(Path(path))
        except (KeyError, TypeError, IndexError):
            raise SystemExit(f"File {k} cannot be used: it is damaged or was changed.") from None
        except ValueError as error:
            raise SystemExit(f"File {k} cannot be used: {error}.") from None
        for other, before in enumerate(readers, 1):
            if before["reader"] == read["reader"]:
                raise SystemExit(f"Files {other} and {k} have the same reader code. Use only the latest file of each reader.")
        readers.append(read)
    for first, second in combinations(readers, 2):
        print_comparison((first["reader"], second["reader"]), compare(first, second))
    for reader in readers:
        print_comparison((reader["reader"], CODE), compare(reader, None))
    print("\nAgreement is not accuracy: it does not say who is right.")


if __name__ == "__main__":
    main(sys.argv[1:])
