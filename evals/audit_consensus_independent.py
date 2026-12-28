"""Rebuild step-2 expert consensus without importing project code.

Research and education only — not medical advice.
The raw annotation CSV is read locally and is never printed.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import ctg  # noqa: F401  (seals half B; nothing else is used from the project)

CLASS_NAME = {"1": "normal", "2": "suspicious", "3": "pathological"}
ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "raw" / "ExpertAnnCTU-UHB-CTG_20150203.csv"
SAVED_PATH = ROOT / "evals" / "results" / "expert_annotation_summary.json"
DEV_PATH = ROOT / "evals" / "splits" / "dev_record_ids.txt"
TEST_PATH = ROOT / "evals" / "splits" / "test_record_ids.txt"
RAW_DIR = ROOT / "data" / "raw" / "ctu-uhb-ctgdb"


def _read_ids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text().splitlines() if line.strip()]


def _expert_vote(labels: list[str]) -> str | None:
    usable = [CLASS_NAME[label] for label in labels if label in CLASS_NAME]
    if not usable or len(set(usable)) != 1:
        return None
    return usable[0]


def rebuild_step2(csv_path: Path) -> dict[str, dict[str, object]]:
    """Return one step-2 consensus entry per record."""
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    experts: dict[str, set[str]] = defaultdict(set)
    with csv_path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            grouped[(row["rec_id"], row["expert_id"])].append(row["eval_step2"])
            experts[row["rec_id"]].add(row["expert_id"])
    table: dict[str, dict[str, object]] = {}
    for record_id in sorted(experts):
        votes = []
        for expert_id in experts[record_id]:
            vote = _expert_vote(grouped[(record_id, expert_id)])
            if vote is not None:
                votes.append(vote)
        split = Counter(votes)
        counts = {name: int(split.get(name, 0)) for name in ("normal", "suspicious", "pathological")}
        if not votes:
            label = "no consensus"
        else:
            top = max(counts.values())
            winners = [name for name, count in counts.items() if count == top]
            label = winners[0] if len(winners) == 1 else "no consensus"
        table[record_id] = {"consensus": label, "votes": counts, "n_votes": len(votes)}
    return table


def header_pos_ii_st(record_id: str) -> dict[str, float | int | None]:
    """Read Pos. II.st. and the sampling rate from the raw header."""
    text = (RAW_DIR / f"{record_id}.hea").read_text()
    fs = None
    n_samples = None
    pos = None
    for line in text.splitlines():
        if line.startswith(record_id + " ") and n_samples is None and ".dat" not in line.split()[0]:
            parts = line.split()
            if len(parts) >= 4:
                fs = float(parts[2])
                n_samples = int(parts[3])
        if "Pos. II.st." in line:
            pos = int(line.split()[-1])
    seconds = None if pos is None or pos < 0 or fs in (None, 0) else pos / fs
    minutes = None if seconds is None else seconds / 60.0
    return {
        "record_id": record_id,
        "fs_hz": fs,
        "n_samples": n_samples,
        "pos_samples": pos,
        "pos_seconds": seconds,
        "pos_minutes": minutes,
    }


def main() -> None:
    rebuilt = rebuild_step2(CSV_PATH)
    saved = json.loads(SAVED_PATH.read_text())["consensus"]
    mismatches = []
    for record_id, item in rebuilt.items():
        other = saved[record_id]["eval_step2"]
        if (
            other["consensus"] != item["consensus"]
            or other["votes"] != item["votes"]
            or other["n_votes"] != item["n_votes"]
        ):
            mismatches.append(record_id)
    extra_saved = sorted(set(saved) - set(rebuilt))
    extra_rebuilt = sorted(set(rebuilt) - set(saved))
    dev = _read_ids(DEV_PATH)
    test = _read_ids(TEST_PATH)
    header_ids = sorted(path.stem for path in RAW_DIR.glob("*.hea"))
    report = {
        "n_rebuilt": len(rebuilt),
        "n_saved": len(saved),
        "n_mismatch": len(mismatches),
        "mismatch_ids": mismatches,
        "extra_saved": extra_saved,
        "extra_rebuilt": extra_rebuilt,
        "n_dev": len(dev),
        "n_dev_unique": len(set(dev)),
        "n_test": len(test),
        "n_test_unique": len(set(test)),
        "n_overlap": len(set(dev) & set(test)),
        "n_union": len(set(dev) | set(test)),
        "n_header_ids": len(header_ids),
        "n_header_unique": len(set(header_ids)),
        "duplicate_header_ids": len(header_ids) - len(set(header_ids)),
        "pos_checks": [header_pos_ii_st(record_id) for record_id in ("1001", "1057", "1068")],
    }
    print(json.dumps(report, indent=2))
    if (
        report["n_rebuilt"] != 552
        or report["n_mismatch"]
        or extra_saved
        or extra_rebuilt
        or report["n_overlap"]
        or report["n_dev"] != 150
        or report["n_test"] != 402
        or report["n_union"] != 552
        or report["duplicate_header_ids"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
