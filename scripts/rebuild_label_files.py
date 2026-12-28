"""Rebuild the two label-trained models that are not in the public copy. No AI call.

    PYTHONPATH=. python scripts/rebuild_label_files.py

Needs the recordings (scripts/download_data.py) and the expert annotation CSV in data/raw/.
Both outputs show expert labels, so git ignores them. Do not publish them.
Each file is checked against the SHA-256 saved when it was first frozen.
Research and education only — not medical advice.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor

import joblib
import numpy as np
from sklearn.base import clone

from agent.category_model import COLUMNS, MODEL_PATH, model_values
from ctg.config import repo_root
from evals import secondary_model
from evals.feature_ceiling import _models
from evals.freeze import _sha
from evals.human_benchmark import eligible_dev_ids
from evals.train_category_model import REPORT_PATH, candidates, load_labels

EVALS = repo_root() / "evals"


def build_category_model(ids: list[str], pool: ProcessPoolExecutor) -> None:
    """The v6 category model that v7 uses: the choice saved in the report, fitted on all ids."""
    ids = sorted(ids, key=int)
    winner = json.loads(REPORT_PATH.read_text())["final_choice"]["winner"]
    rows = list(pool.map(model_values, ids, chunksize=8))
    x = np.asarray([[row[name] for name in COLUMNS] for row in rows])
    final = clone(candidates()[winner]).fit(x, np.asarray(load_labels(ids), dtype=object).astype(str))
    model = {
        "pipeline": final,
        "columns": list(COLUMNS),
        "medians": final.named_steps["impute"].statistics_.tolist(),
        "winner": winner,
        "training_record_ids": ids,
    }
    joblib.dump(model, MODEL_PATH)


def build_secondary_model(ids: list[str], pool: ProcessPoolExecutor) -> None:
    """The comparison model of the v4 test."""
    matrix = np.asarray(list(pool.map(secondary_model.record_values, ids, chunksize=8)))
    pipeline = _models()["logistic_regression"].fit(matrix, np.asarray(load_labels(ids)))
    saved = {"pipeline": pipeline, "columns": list(secondary_model.COLUMNS), "training_record_ids": ids}
    joblib.dump(saved, secondary_model.MODEL_PATH)


def main() -> None:
    targets = {MODEL_PATH: "final_freeze.json", secondary_model.MODEL_PATH: "locked_freeze.json"}
    for path in targets:
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    dev = eligible_dev_ids()
    half_a = (EVALS / "splits" / "test_half_a_eligible_ids.txt").read_text().split()
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        build_category_model(dev + half_a, pool)
        build_secondary_model(dev, pool)
    for path, manifest in targets.items():
        frozen = json.loads((EVALS / manifest).read_text())["files"][path.relative_to(repo_root()).as_posix()]
        print(path.name, "same as the frozen file" if _sha(path) == frozen else "DIFFERS from the frozen file")


if __name__ == "__main__":
    main()
