"""The secondary system of the final test: code decides "pathological", v4 decides the rest.

    python -m evals.secondary_model   # fit once on the 125 development records

The model is the primary model of evals/pathological_misses.py: logistic regression on set A,
the 25 feature values and the research risk score that v4 received. Same settings, no tuning.
Research and education only — not medical advice.
"""

from __future__ import annotations

import json
from typing import Any

import joblib
import numpy as np

from agent.mcp_tools import sanitize_tool_result
from ctg.config import repo_root
from evals.feature_ceiling import FEATURE_NAMES, _as_float, _models
from evals.score_dev_run import sent_results
from mcp_server.server import compute_features, predict_risk

RISK = "probability_acidosis"
COLUMNS = (*FEATURE_NAMES, RISK)
RESULTS = repo_root() / "evals" / "results"
MODEL_PATH = RESULTS / "secondary_model_set_a.joblib"
INFO_PATH = RESULTS / "secondary_model_set_a.json"
DEV_RUN = RESULTS / "v4_inputs5_dev_run1.json"


def values(features: dict[str, Any], risk: dict[str, Any]) -> list[float]:
    return [_as_float(features[name]) for name in FEATURE_NAMES] + [_as_float(risk[RISK])]


def sent_values(row: dict[str, Any]) -> list[float]:
    """The 26 values as v4 received them in a saved run."""
    return values(sent_results(row, "compute_features")[0], sent_results(row, "predict_risk")[0])


def record_values(record_id: str) -> list[float]:
    """The same 26 values straight from the tools, so a failed v4 row does not lose them."""
    features = sanitize_tool_result("compute_features", compute_features(record_id))
    risk = sanitize_tool_result("predict_risk", predict_risk(record_id))
    if features.get("ok") is not True or risk.get("ok") is not True:
        raise ValueError(f"{record_id}: a tool returned an error")
    return values(features, risk)


def load_secondary() -> dict[str, Any]:
    return joblib.load(MODEL_PATH)


def predict(model: dict[str, Any], matrix: np.ndarray) -> list[str]:
    return [str(label) for label in model["pipeline"].predict(matrix)]


def combine(v4: list[str | None], alone: list[str | None]) -> list[str | None]:
    """The model alone decides pathological. Otherwise v4's answer stands, except that a
    v4 "pathological" becomes suspicious. A missing answer from either one means no answer."""
    out: list[str | None] = []
    for answer, model in zip(v4, alone, strict=True):
        if answer is None or model is None:
            out.append(None)
        elif model == "pathological":
            out.append("pathological")
        else:
            out.append("suspicious" if answer == "pathological" else answer)
    return out


def main() -> None:
    for path in (MODEL_PATH, INFO_PATH):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    rows = json.loads(DEV_RUN.read_text())["cases"]
    dev = set((repo_root() / "evals/splits/dev_record_ids.txt").read_text().split())
    ids = [str(row["record_id"]) for row in rows]
    if len(ids) != 125 or not set(ids) <= dev:
        raise ValueError("expected the 125 eligible development records")
    matrix = np.asarray([sent_values(row) for row in rows])
    pipeline = _models()["logistic_regression"].fit(matrix, np.asarray([row["consensus_step2"] for row in rows]))
    joblib.dump({"pipeline": pipeline, "columns": list(COLUMNS), "training_record_ids": ids}, MODEL_PATH)
    info = {
        "estimator": "median imputation, standard scaling, logistic regression, balanced class weights",
        "n_training_records": len(ids),
        "training_split": "development only",
        "columns": list(COLUMNS),
        "classes": [str(c) for c in pipeline.classes_],
        "coefficients": pipeline.named_steps["model"].coef_.tolist(),
        "intercepts": pipeline.named_steps["model"].intercept_.tolist(),
    }
    INFO_PATH.write_text(json.dumps(info, indent=2) + "\n")
    print(f"fitted on {len(ids)} development records, {len(COLUMNS)} values")


if __name__ == "__main__":
    main()
