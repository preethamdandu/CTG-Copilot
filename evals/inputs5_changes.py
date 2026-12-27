"""List which development records change from inputs-4 to inputs-5, and how. No model call."""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from ctg.config import load_config, repo_root
from ctg.inputs5 import analysis_window
from ctg.load import load_record
from ctg.preprocess import fill_short_gaps
from ctg.window import stage_two_end_sample
from evals.feature_ceiling import FEATURE_NAMES
from evals.score_baselines import eligible_dev
from mcp_server.server import feature_payload

CONFLICT_BPM = 20.0
CLASSES = ("normal", "suspicious", "pathological")


def compare(item: tuple[str, str]) -> dict[str, Any]:
    record_id, consensus = item
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    payloads: dict[str, dict[str, Any]] = {}
    row: dict[str, Any] = {"record_id": record_id, "consensus": consensus, "inputs4_error": None}
    for version in ("inputs-4", "inputs-5"):
        try:
            payloads[version] = feature_payload(
                record_id, record.fhr, record.uc, record.fs, input_version=version, metadata=record.metadata
            )
        except ValueError as exc:
            if version == "inputs-5":
                raise
            row["inputs4_error"] = str(exc)
            payloads[version] = {}
    old, new = payloads["inputs-4"], payloads["inputs-5"]
    row["changed"] = {
        name: [old.get(name), new.get(name)] for name in FEATURE_NAMES if old.get(name) != new.get(name)
    }
    for version, payload in payloads.items():
        short, long = payload.get("baseline_bpm"), payload.get("baseline_bpm_60min")
        gap = None if short is None or long is None else abs(short - long)
        row[f"{version}_baseline_gap_bpm"] = gap
    # Did inputs-4 fill a gap at the window end from a later sample?
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    row["inputs5_case"] = analysis_window(record.fhr, record.uc, record.fs, end).case
    full = fill_short_gaps(record.fhr, fs=record.fs)[:end]
    inside = fill_short_gaps(record.fhr[:end], fs=record.fs)
    row["inputs4_samples_filled_from_after_window"] = int((np.isfinite(full) & ~np.isfinite(inside)).sum())
    return row


def _count(rows: list[dict[str, Any]], test: Any) -> dict[str, int]:
    found = Counter(row["consensus"] for row in rows if test(row))
    return {name: found[name] for name in CLASSES}


def main() -> None:
    out = repo_root() / "evals" / "results" / "inputs5_dev_changes.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    items = eligible_dev()
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(compare, items, chunksize=8))

    def conflict(version: str) -> Any:
        return lambda row: (row[f"{version}_baseline_gap_bpm"] or 0.0) > CONFLICT_BPM

    report = {
        "n_records": len(rows),
        "class_counts": _count(rows, lambda row: True),
        "baseline_gap_over_20_bpm": {v: _count(rows, conflict(v)) for v in ("inputs-4", "inputs-5")},
        "baseline_gap_records": {
            v: [r["record_id"] for r in rows if conflict(v)(r)] for v in ("inputs-4", "inputs-5")
        },
        "no_ten_minute_baseline": {
            v: _count(rows, lambda r, v=v: r[f"{v}_baseline_gap_bpm"] is None) for v in ("inputs-4", "inputs-5")
        },
        "inputs4_filled_from_after_window": [
            r["record_id"] for r in rows if r["inputs4_samples_filled_from_after_window"]
        ],
        "inputs5_cases": {
            case: [r["record_id"] for r in rows if r["inputs5_case"] == case]
            for case in ("deceleration_floor", "level_change", "unconfirmed", "no_recent_signal")
        },
        "records_with_any_change": [r["record_id"] for r in rows if r["changed"]],
        "n_unchanged": sum(not r["changed"] for r in rows),
        "changed_by_field": dict(Counter(name for r in rows for name in r["changed"]).most_common()),
        "rows": rows,
    }
    with out.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}))
    for r in rows:
        if r["changed"]:
            print(r["record_id"], r["consensus"], r["inputs5_case"], json.dumps(r["changed"]))


if __name__ == "__main__":
    main()
