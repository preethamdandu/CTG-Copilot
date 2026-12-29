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
from ctg.preprocess import MIN_VALID_FRACTION
from ctg.window import stage_two_end_sample
from viewer.display import filters, read_recording, read_so_far
from viewer.header import background, outcome
from viewer.hour import HOUR, signal_share

TRIAL = repo_root() / "evals" / "results" / "explanations_v7_trial10.json"
SPLITS = repo_root() / "evals" / "splits"
OUT = repo_root() / "web" / "records"
REPLAY = repo_root() / "web" / "replay"
CHANGING = ("hour", "marks", "alerts", "alert_groups", "falls_in_30", "not_checked")
KEEP = ("category", "class_probabilities", "doubtful", "doubt_reasons")
READING_FIELDS = {"columns", "hour", "marks", "alerts", "alert_groups", "falls_in_30", "not_checked", "trace", "ends", "second_stage"}
RECORD_FIELDS = {"record_id", "v7", "background", "outcome", *READING_FIELDS}
HALF_A_EXAMPLES = {"1382", "1165"}
TOO_LITTLE = "a heart rate in only {share:.0f}% of the last hour"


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
        stage_two = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        stage_two = None  # not marked, so the last hour of the recording is read
        share = signal_share(record.fhr, record.fs, int(record.fhr.size))
        if share <= MIN_VALID_FRACTION:
            raise ValueError(TOO_LITTLE.format(share=100 * share)) from None
    return {
        "record_id": record_id,
        "v7": demo_row(saved) if saved else None,
        "background": background(record.metadata),
        "outcome": outcome(record.metadata),
        **read_recording(record.fhr, record.uc, record.fs, stage_two),
    }


def changes(minutes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is new at each minute of a replay. The signal itself is in the file of the record."""
    steps: list[dict[str, Any]] = []
    before: dict[str, Any] = {"columns": [None] * 6, "trace": {"baseline": [None] * 360}}
    for number, data in enumerate(minutes, 1):
        seen = data["trace"]["fhr"][: 60 * number]
        step: dict[str, Any] = {"gap": next((k for k, v in enumerate(reversed(seen)) if v is not None), len(seen))}
        step |= {key: data[key] for key in CHANGING if data[key] != before.get(key)}
        if columns := {str(k): c for k, c in enumerate(data["columns"]) if c != before["columns"][k]}:
            step["columns"] = columns
        for key in ("uc_unusable", "uc_not_separable"):
            if data["trace"][key] != before["trace"].get(key):
                step[key] = data["trace"][key]
        old, new = before["trace"]["baseline"], data["trace"]["baseline"]
        if moved := [k for k in range(len(new)) if new[k] != old[k]]:
            step["baseline"] = [moved[0], new[moved[0] : moved[-1] + 1]]
        steps.append(step)
        before = data
    return steps


def join(steps: list[dict[str, Any]], trace: dict[str, Any]) -> list[dict[str, Any]]:
    """The reverse of ``changes``, as web/replay.js does it. Used by the tests."""
    now: dict[str, Any] = {"columns": [None] * 6}
    baseline: list[float | None] = [None] * 360
    minutes = []
    for number, step in enumerate(steps, 1):
        now |= {key: step[key] for key in (*CHANGING, "uc_unusable", "uc_not_separable") if key in step}
        now["columns"] = [step.get("columns", {}).get(str(k), c) for k, c in enumerate(now["columns"])]
        if "baseline" in step:
            first, values = step["baseline"]
            baseline = [*baseline[:first], *values, *baseline[first + len(values) :]]
        signal = {}
        for key, seen in (("fhr", 60 * number - step["gap"]), ("uc", 60 * number)):
            signal[key] = [*trace[key][:seen], *[None] * (3600 - seen)]
        minutes.append(
            {key: now[key] for key in ("columns", *CHANGING)}
            | {"trace": {**signal, "baseline": baseline, "uc_unusable": now["uc_unusable"], "uc_not_separable": now["uc_not_separable"]}}
        )
    return minutes


def build_replay(record_id: str) -> list[dict[str, Any]]:
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        end = int(record.fhr.size)
    return changes([read_so_far(record.fhr, record.uc, record.fs, end, minute) for minute in range(1, HOUR + 1)])


def _build(job: tuple[str, dict[str, Any] | None]) -> dict[str, Any] | str:
    try:
        result = build_record(*job)
    except ValueError as error:
        return str(error)
    _write(REPLAY / f"{job[0]}.js", "window.openReplay", {"record_id": job[0], "steps": build_replay(job[0])})
    return result


def _write(path: Path, call: str, body: Any) -> None:
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_text(f"// Written by scripts/build_demo.py. Development records only.\n{call}({text});\n")


def main() -> None:
    rows = {str(row["record_id"]): row for row in json.loads(TRIAL.read_text())["rows"]}
    ids = [*rows, *sorted(set(_ids("dev_record_ids.txt")) - set(rows), key=int)]
    refuse_test_records(ids)
    OUT.mkdir(exist_ok=True)
    REPLAY.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        results = list(pool.map(_build, [(i, rows.get(i)) for i in ids], chunksize=4))
    index: list[dict[str, Any]] = []
    left_out: list[str] = []
    for record_id, result in zip(ids, results, strict=True):
        if isinstance(result, str):
            left_out.append(f"{record_id}: {result}")
            continue
        v7 = result["v7"]
        summary = {"category": v7["category"], "doubtful": v7["doubtful"]} if v7 else None
        marked = result["ends"] == "the first stage"
        index.append({"record_id": record_id, "v7": summary, "end_marked": marked, "filters": filters(result)})
        _write(OUT / f"{record_id}.js", "window.openRecord", result)
    _write(OUT / "index.js", "window.setIndex", index)
    print(f"{len(index)} recordings written. Left out: {'; '.join(left_out)}")


if __name__ == "__main__":
    main()
