"""Write the recordings of the website, one small file each, into web/records/. No AI call.

    PYTHONPATH=. python scripts/build_demo.py

Uses the 150 ids in evals/splits/dev_record_ids.txt, and the ten records of the saved explanation
trial with their saved v7 result. Two of those ten, 1382 and 1165, are from half A, which is
development data since 2026-12-27 (evals/PROTOCOL.md). Half B is never used. No expert label is read or written.
Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from agent.reasons import LABELS
from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.sealed import refuse_half_b
from ctg.window import stage_two_end_sample
from viewer.header import background, outcome
from viewer.hour import read_hour

TRIAL = repo_root() / "evals" / "results" / "explanations_v7_trial10.json"
SPLITS = repo_root() / "evals" / "splits"
OUT = repo_root() / "web" / "records"
KEEP = ("category", "class_probabilities", "doubtful", "doubt_reasons")
RECORD_FIELDS = {"record_id", "v7", "columns", "hour", "marks", "possible_prolonged", "trace", "background", "outcome"}
HALF_A_EXAMPLES = {"1382", "1165"}
NO_END = "The file does not mark the end of the first stage of labour, so the hour to read cannot be placed."


def _ids(name: str) -> list[str]:
    return (SPLITS / name).read_text().split()


def refuse_test_records(record_ids: list[str]) -> None:
    refuse_half_b(record_ids)
    if set(record_ids) - set(_ids("dev_record_ids.txt")) - HALF_A_EXAMPLES:
        raise PermissionError("only development records may be shown")


def demo_row(row: dict[str, Any]) -> dict[str, Any]:
    """The saved v7 result. The language model's words are included only if every check passed."""
    passed = row["status"] == "completed" and not row["problems"]
    return {
        **{key: row[key] for key in KEEP},
        "reasons_from_code": [r | {"unit": LABELS[r["field"]][1]} for r in row["reasons_from_code"]],
        "explanation": row["explanation"] if passed else None,
        "guidelines": row["guidelines"] if passed else [],
    }


def build_record(record_id: str, saved: dict[str, Any] | None) -> dict[str, Any]:
    """Raises ValueError with a reason when the recording cannot be processed."""
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError as error:
        raise ValueError(NO_END) from error
    return {
        "record_id": record_id,
        "v7": demo_row(saved) if saved else None,
        "background": background(record.metadata),
        "outcome": outcome(record.metadata),
        **read_hour(record.fhr, record.uc, record.fs, end),
    }


def _build(job: tuple[str, dict[str, Any] | None]) -> dict[str, Any] | str:
    try:
        return build_record(*job)
    except ValueError as error:
        return str(error)


def _write(path: Path, call: str, body: Any) -> None:
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_text(f"// Written by scripts/build_demo.py. Development records only.\n{call}({text});\n")


def main() -> None:
    rows = {str(row["record_id"]): row for row in json.loads(TRIAL.read_text())["rows"]}
    ids = [*rows, *sorted(set(_ids("dev_record_ids.txt")) - set(rows), key=int)]
    refuse_test_records(ids)
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        results = list(pool.map(_build, [(i, rows.get(i)) for i in ids], chunksize=8))
    index = []
    for record_id, result in zip(ids, results, strict=True):
        problem = result if isinstance(result, str) else None
        v7 = None if problem else result["v7"]
        summary = {"category": v7["category"], "doubtful": v7["doubtful"]} if v7 else None
        index.append({"record_id": record_id, "v7": summary, "problem": problem})
        if not problem:
            _write(OUT / f"{record_id}.js", "window.openRecord", result)
    _write(OUT / "index.js", "window.setIndex", index)
    failed = [row["record_id"] for row in index if row["problem"]]
    print(f"{len(ids) - len(failed)} recordings written, {len(failed)} could not be processed: {' '.join(failed)}")


if __name__ == "__main__":
    main()
