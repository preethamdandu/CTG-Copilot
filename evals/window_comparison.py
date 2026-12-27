"""Compare the agent's 60-minute window with the experts' 30-minute step-2 window.

Development records only. No model call and no scoring. Ids and consensus come from
the saved v4 run, so the annotation file is not opened.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ctg.config import load_config, repo_root
from ctg.inputs5 import analysis_window
from ctg.load import load_record
from ctg.window import INPUTS4_MINUTES, stage_two_end_sample

EXPERT_MINUTES = 30.0


def compare(record_id: str) -> dict[str, float | int | str]:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    fs = record.fs
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    window = analysis_window(record.fhr, record.uc, fs, end)
    size = window.fhr.size
    # First sample of the experts' step-2 window, counted inside the agent's window.
    split = max(0, size - int(round(EXPERT_MINUTES * 60.0 * fs)))
    valid = np.isfinite(window.fhr)
    starts = [first for first, _last, _kind in window.events()]
    return {
        "record_id": record_id,
        "agent_window_minutes": size / fs / 60.0,
        "minutes_before_expert_window": split / fs / 60.0,
        "valid_minutes_before": float(valid[:split].sum() / fs / 60.0),
        "valid_minutes_inside": float(valid[split:].sum() / fs / 60.0),
        "decelerations_before": sum(first < split for first in starts),
        "decelerations_inside": sum(first >= split for first in starts),
    }


def main() -> None:
    results = repo_root() / "evals" / "results"
    out = results / "window_comparison_dev.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    splits = repo_root() / "evals" / "splits"
    dev = set((splits / "dev_record_ids.txt").read_text().split())
    locked = set((splits / "test_record_ids.txt").read_text().split())
    cases = json.loads((results / "v4_inputs5_dev_run1.json").read_text())["cases"]
    consensus = {str(case["record_id"]): case["consensus_step2"] for case in cases}
    if len(consensus) != 125 or not set(consensus) <= dev or set(consensus) & locked:
        raise ValueError("expected the 125 eligible development records only")
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(compare, consensus, chunksize=8))
    for row in rows:
        row["consensus_step2"] = consensus[str(row["record_id"])]
    summary = {}
    for name in ("all", "normal", "suspicious", "pathological"):
        group = [r for r in rows if name in ("all", r["consensus_step2"])]
        before = sum(r["decelerations_before"] for r in group)
        inside = sum(r["decelerations_inside"] for r in group)
        summary[name] = {
            "records": len(group),
            "records_with_signal_before": sum(r["valid_minutes_before"] > 0 for r in group),
            "records_with_full_60_minutes": sum(r["agent_window_minutes"] >= INPUTS4_MINUTES for r in group),
            "median_minutes_before": float(np.median([r["minutes_before_expert_window"] for r in group])),
            "decelerations_before": before,
            "decelerations_inside": inside,
            "share_before": before / (before + inside),
            "records_with_decelerations_before": sum(r["decelerations_before"] > 0 for r in group),
        }
    with out.open("x") as handle:
        handle.write(json.dumps({"expert_minutes": EXPERT_MINUTES, "summary": summary, "rows": rows}, indent=2) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
