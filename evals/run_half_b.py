"""Apply frozen v7 once to half B. Nothing is scored here and no language model is called.

    python -m evals.run_half_b dev-test
    CTG_OPEN_SEALED_HALF_B=open-half-b python -m evals.run_half_b run

There is no option for another model. The run refuses to start unless every file of v7, the
package versions and the test tools match the hashes in evals/PROTOCOL.md and everything is
committed. A marker file is written before half B is opened, so there is no second run.
Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.category_model import CATEGORIES, decide, load_category_model, model_values
from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.sealed import HALF_B, IDS_PATH, half_b_is_open
from ctg.signal_quality import signal_check_for_record
from evals import freeze_final
from evals.freeze import FreezeError, _sha

ROOT = repo_root()
RESULTS = ROOT / "evals" / "results"
PROTOCOL = ROOT / "evals" / "PROTOCOL.md"
V7_FREEZE = "b1eb678c6c2b0f58c6f67df108220560def01e78a5cd3a33f0adda2d57e1c90a"
TOOLS = (
    "evals/run_half_b.py",
    "evals/score_half_b.py",
    "evals/freeze.py",
    "evals/freeze_final.py",
    "evals/score_locked.py",
    "evals/score_dev_run.py",
    "evals/metrics.py",
    "evals/human_benchmark.py",
)
N_ELIGIBLE = 171
STARTED = RESULTS / "started_v7_half_b.json"
RUN = RESULTS / "v7_half_b.json"
ROW_KEYS = {"record_id", "status", "category", "class_probabilities", "doubtful", "doubt_reasons", "error_type"}


class LeakError(RuntimeError):
    """A label is in the run file, or a half B record was used in training."""


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def verify() -> dict[str, str]:
    """Stop unless this is frozen v7, tested by the committed tools. Opens no record."""
    if _sha(freeze_final.MANIFEST) != V7_FREEZE:
        raise FreezeError("this is not the freeze of v7")
    problems = freeze_final.problems()
    protocol = PROTOCOL.read_text()
    problems += [f"{name}: its hash is not in the protocol" for name in TOOLS if _sha(ROOT / name) not in protocol]
    if git("status", "--porcelain"):
        problems.append("there are uncommitted changes")
    if problems:
        raise FreezeError("; ".join(problems))
    if not HALF_B.isdisjoint(load_category_model()["training_record_ids"]):
        raise LeakError("a half B record was used in training")
    return {"freeze_sha256": V7_FREEZE, "git_commit": git("rev-parse", "HEAD")}


def eligible(ids: list[str]) -> dict[str, str]:
    """Records with a usable end of the first stage and no tie, with their consensus.

    The runner keeps the ids only. The scorer uses the labels.
    """
    raw = ROOT / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    found = {}
    for record_id in ids:
        label = str(table[record_id]["eval_step2"]["consensus"])
        if load_record(raw / record_id).metadata.get("pos_ii_stage_sample") != -1 and label != "no consensus":
            found[record_id] = label
    return found


def answer(record_id: str) -> dict[str, Any]:
    """v7's category, class scores and doubt mark. An error is saved and counts as a miss."""
    row: dict[str, Any] = {**dict.fromkeys(ROW_KEYS), "record_id": record_id}
    try:
        if not signal_check_for_record(record_id).can_assess:
            return row | {"status": "cannot_assess"}
        decision = decide(model_values(record_id), load_category_model())
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - the plan counts any error as a miss
        return row | {"status": "failed", "error_type": type(exc).__name__}
    return row | {
        "status": "completed",
        "category": decision["category"],
        "class_probabilities": decision["class_probabilities"],
        "doubtful": decision["doubt_from_code"],
        "doubt_reasons": decision["doubt_from_code_reasons"],
    }


def answers(ids: list[str]) -> list[dict[str, Any]]:
    with ProcessPoolExecutor(max_workers=4) as pool:
        return list(pool.map(answer, ids, chunksize=8))


def check_rows(rows: list[dict[str, Any]], ids: list[str]) -> None:
    if [row["record_id"] for row in rows] != ids:
        raise ValueError("the run does not hold every eligible record once, in order")
    for row in rows:
        if set(row) != ROW_KEYS:
            raise LeakError("a row has a field that is not v7's answer")
        if (row["status"] == "completed") != (row["category"] in CATEGORIES):
            raise ValueError("a row has no valid answer")


def write_new(path: Path, body: dict[str, Any]) -> None:
    with path.open("x") as handle:
        handle.write(json.dumps(body, indent=2) + "\n")


def dev_test() -> None:
    """Development records only: eligibility and answers must equal the saved ones."""
    if half_b_is_open():
        raise PermissionError("the development test runs with half B sealed")
    splits = ROOT / "evals" / "splits"
    for name, saved in (
        ("dev_record_ids.txt", [str(r["record_id"]) for r in json.loads((RESULTS / "v4_inputs5_dev_run1.json").read_text())["cases"]]),
        ("test_half_a_record_ids.txt", (splits / "test_half_a_eligible_ids.txt").read_text().split()),
    ):
        if sorted(eligible((splits / name).read_text().split())) != sorted(saved):
            raise ValueError(f"the eligible records of {name} do not reproduce")
    trial = json.loads((RESULTS / "explanations_v7_trial10.json").read_text())["rows"]
    ids = [str(row["record_id"]) for row in trial]
    rows = answers(ids)
    check_rows(rows, ids)
    keys = ("category", "class_probabilities", "doubtful", "doubt_reasons")
    if [[row[k] for k in keys] for row in rows] != [[row[k] for k in keys] for row in trial]:
        raise ValueError("the saved v7 answers do not reproduce")
    print("development test passed: 290 eligible ids and 10 saved v7 answers reproduce")


def run() -> None:
    if STARTED.exists() or RUN.exists():
        raise FileExistsError("v7 has already been started on half B and is run once")
    stamp = verify()
    if not half_b_is_open():
        raise PermissionError("half B is sealed; see ctg/sealed.py")
    write_new(STARTED, {**stamp, "started": datetime.now(timezone.utc).isoformat()})
    ids = list(eligible(Path(IDS_PATH).read_text().split()))
    if len(ids) != N_ELIGIBLE:
        raise ValueError(f"{len(ids)} records are eligible, the plan says {N_ELIGIBLE}")
    rows = answers(ids)
    check_rows(rows, ids)
    write_new(RUN, {"note": "The one run of frozen v7 on half B. No labels.", **stamp, "rows": rows})
    print(f"finished: {len(rows)} records, {dict(Counter(row['status'] for row in rows))}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("action", choices=("dev-test", "run"))
    dev_test() if parser.parse_args().action == "dev-test" else run()
