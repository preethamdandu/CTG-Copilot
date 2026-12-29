"""Choose the fixed recordings of the practice and study pages, by docs/study_rules.md.

    PYTHONPATH=. python scripts/choose_sets.py

Reads only the public files in web/records/. Research only, not for clinical use.
"""

from __future__ import annotations

import json
from typing import Any

from ctg.config import repo_root

WEB = repo_root() / "web"
OUT = WEB / "sets.js"
MAX_MISSING_PERCENT = 15
MIN_USABLE_SECONDS = 0.8 * 3600
STUDY, PRACTICE = 20, 10
WINDOW_SECONDS, WINDOWS = 600, 6
MAX_WINDOW_MISSING, MAX_WINDOW_UNUSABLE = 0.15, 0.20
START_MINUTES, RECORDING_SECONDS, MARK_SECONDS = 4, 40, 8  # planned, not measured


def _body(path: str) -> Any:
    text = (WEB / "records" / path).read_text()
    return json.loads(text[text.index("(") + 1 : text.rindex(")")])


def can_be_chosen(row: dict[str, Any], record: dict[str, Any]) -> bool:
    unusable = sum(part["end"] - part["start"] for part in record["trace"]["uc_unusable"])
    return row["end_marked"] and not row["v7"] and record["hour"]["missing"] <= MAX_MISSING_PERCENT and 3600 - unusable >= MIN_USABLE_SECONDS


def evenly(ids: list[str], count: int) -> list[str]:
    return [ids[int((k + 0.5) * len(ids) / count)] for k in range(count)]


def window_of(place: int, trace: dict[str, Any]) -> int:
    """The first second of the window. Only the presence of signal is looked at."""
    for step in range(WINDOWS):
        start = (place + step) % WINDOWS * WINDOW_SECONDS
        end = start + WINDOW_SECONDS
        missing = sum(value is None for value in trace["fhr"][start:end]) / WINDOW_SECONDS
        unusable = sum(max(0, min(end, part["end"]) - max(start, part["start"])) for part in trace["uc_unusable"]) / WINDOW_SECONDS
        if missing <= MAX_WINDOW_MISSING and unusable <= MAX_WINDOW_UNUSABLE:
            return start
    raise ValueError("no window has enough signal")


def expected_marks(sets: dict[str, Any]) -> dict[str, int]:
    """What the code marks in the windows. Only counted, never used to choose them."""
    counts = {"falls": 0, "contractions": 0}
    for record_id, start in zip(sets["study"], sets["windows"], strict=True):
        for mark in _body(f"{record_id}.js")["marks"]:
            if start <= mark["start"] < start + WINDOW_SECONDS and mark["kind"] != "acceleration":
                counts["contractions" if mark["kind"] == "contraction" else "falls"] += 1
    return counts


def planned_minutes(marks: int) -> int:
    return round(START_MINUTES + (STUDY * RECORDING_SECONDS + marks * MARK_SECONDS) / 60)


def choose() -> dict[str, list[Any]]:
    ids = sorted((row["record_id"] for row in _body("index.js") if can_be_chosen(row, _body(f"{row['record_id']}.js"))), key=int)
    study = evenly(ids, STUDY)
    windows = [window_of(place, _body(f"{i}.js")["trace"]) for place, i in enumerate(study)]
    return {"study": study, "practice": evenly([i for i in ids if i not in study], PRACTICE), "windows": windows}


def main() -> None:
    sets = choose()
    OUT.write_text(f'// Written by scripts/choose_sets.py. The rule is in docs/study_rules.md.\n"use strict";\n\nconst SETS = {json.dumps(sets)};\n')
    print(sets)
    marks = expected_marks(sets)
    print(f"Marks to expect: {marks}. Planned time: about {planned_minutes(sum(marks.values()))} minutes.")


if __name__ == "__main__":
    main()
