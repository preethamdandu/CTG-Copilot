"""How much of the full height of the variability the site's estimate shows, on the site's own recordings.

    PYTHONPATH=. python scripts/variability_share.py

Needs the downloaded recordings. For each minute of baseline segments: the 10th to 90th percentile spread, divided by
highest minus lowest. Prints only. Research only, not for clinical use.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.preprocess import fill_short_gaps
from ctg.window import stage_two_end_sample
from scripts.build_demo import OUT, refuse_test_records
from viewer import hour, measure


def shares(record_id: str) -> list[float]:
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        end = int(record.fhr.size)
    data = hour.read_hour(record.fhr, record.uc, record.fs, end)
    fs = record.fs
    rate = hour._last_hour(fill_short_gaps(np.asarray(record.fhr, dtype=float)[:end], fs=fs), fs, end)
    points = np.arange(0, hour.SECONDS, measure.GRID_SECONDS)
    line = np.interp(np.arange(rate.size) / fs, points, [np.nan if v is None else v for v in data["trace"]["baseline"]])
    quiet = measure.leave_out(rate - line, fs, [(m["start"], m["end"]) for m in data["marks"] if m["kind"] != "contraction"])
    found = []
    for minute in quiet.reshape(hour.HOUR, -1):
        judged = minute[np.isfinite(minute) & (np.abs(minute) <= measure.VARIABILITY_BAND)]
        if judged.size >= measure.MINUTE_SIGNAL * minute.size and np.ptp(judged) > 0:
            found.append(measure._spread(judged) / float(np.ptp(judged)))
    return found


def main() -> None:
    ids = sorted(path.stem for path in OUT.glob("[0-9]*.js"))
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        found = np.concatenate(list(pool.map(shares, ids, chunksize=4)))
    low, middle, high = np.percentile(found, [25, 50, 75])
    print(f"{len(ids)} recordings, {found.size} minutes. Middle {middle:.2f}, middle half {low:.2f} to {high:.2f}")


if __name__ == "__main__":
    main()
