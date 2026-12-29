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


def _body(path: str) -> Any:
    text = (WEB / "records" / path).read_text()
    return json.loads(text[text.index("(") + 1 : text.rindex(")")])


def can_be_chosen(row: dict[str, Any], record: dict[str, Any]) -> bool:
    unusable = sum(part["end"] - part["start"] for part in record["trace"]["uc_unusable"])
    return row["end_marked"] and not row["v7"] and record["hour"]["missing"] <= MAX_MISSING_PERCENT and 3600 - unusable >= MIN_USABLE_SECONDS


def evenly(ids: list[str], count: int) -> list[str]:
    return [ids[int((k + 0.5) * len(ids) / count)] for k in range(count)]


def choose() -> dict[str, list[str]]:
    ids = sorted((row["record_id"] for row in _body("index.js") if can_be_chosen(row, _body(f"{row['record_id']}.js"))), key=int)
    study = evenly(ids, STUDY)
    return {"study": study, "practice": evenly([i for i in ids if i not in study], PRACTICE)}


def main() -> None:
    sets = choose()
    OUT.write_text(f'// Written by scripts/choose_sets.py. The rule is in docs/study_rules.md.\n"use strict";\n\nconst SETS = {json.dumps(sets)};\n')
    print(sets)


if __name__ == "__main__":
    main()
