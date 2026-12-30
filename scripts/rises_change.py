"""What version 5 (viewer/rises.py, switched off) would show differently in the 149 saved recordings. Totals and record numbers.

    PYTHONPATH=. python scripts/rises_change.py

Development recordings only, no expert label. Nothing is tuned to this. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from scripts import candidates
from scripts.build_demo import refuse_test_records
from scripts.next_reading_safety import saved_ids
from viewer import display, rises

OUT = repo_root() / "docs" / "rises_change.json"


def compare(record_id: str) -> dict[str, Any]:
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        stage_two = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        stage_two = None
    old, new = (read(record.fhr, record.uc, record.fs, stage_two) for read in (display.read_recording, rises.read_recording))
    marks = {kind: [[m for m in data["marks"] if m["kind"] == kind] for data in (old, new)] for kind in ("fall", "shallow", "acceleration")}
    end = stage_two or int(record.fhr.size)
    scored = [m for m in candidates.read_hour(record.fhr, record.uc, record.fs, end, {}, {}, rises.RISES)["marks"] if m["kind"] == "acceleration"]
    return {
        "record_id": record_id,
        "accelerations": [len(some) for some in marks["acceleration"]],
        "shallow": [len(some) for some in marks["shallow"]],
        "same": marks["fall"][0] == marks["fall"][1] and old["trace"] == new["trace"] and old["alerts"] == new["alerts"],
        "shallow_same": marks["shallow"][0] == marks["shallow"][1],
        "accelerations_as_scored": marks["acceleration"][1] == scored,
        "variability": [data["hour"]["variability"] for data in (old, new)],
    }


def main() -> None:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        rows = list(pool.map(compare, saved_ids(), chunksize=4))
    moved = [abs(a - b) for a, b in (row["variability"] for row in rows) if a is not None and b is not None]
    result = {
        "recordings": len(rows),
        "same_baseline_falls_and_alerts": sum(row["same"] for row in rows),
        "accelerations": [sum(row["accelerations"][k] for row in rows) for k in (0, 1)],
        "without_accelerations": [sum(not row["accelerations"][k] for row in rows) for k in (0, 1)],
        "shallow": [sum(row["shallow"][k] for row in rows) for k in (0, 1)],
        "same_shallow_falls": sum(row["shallow_same"] for row in rows),
        "same_accelerations_as_scored": sum(row["accelerations_as_scored"] for row in rows),
        "shallow_changed_in": [row["record_id"] for row in rows if row["shallow"][0] != row["shallow"][1]],
        "variability_of_the_hour_changed": sum(some > 0 for some in moved),
        "largest_change_of_variability": round(max(moved), 1),
    }
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(result)


if __name__ == "__main__":
    main()
