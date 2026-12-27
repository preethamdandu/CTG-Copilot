"""Feature-ceiling models for expert consensus on eligible development records.

No language model is called. Preprocessing stays inside each fold.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from agent.mcp_tools import sanitize_tool_result
from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from ctg.load import load_record
from evals.human_benchmark import eligible_dev_ids
from evals.metrics import balanced_accuracy, class_recall, pathological_false_alarm_rate
from evals.run_evals import require_inputs4
from mcp_server.server import compute_features

FEATURE_NAMES = (
    "baseline_bpm",
    "stv_ms",
    "variability_bpm",
    "n_accelerations",
    "n_early",
    "n_late",
    "n_variable",
    "n_prolonged",
    "invalid_fraction",
    "baseline_bpm_60min",
    "variability_bpm_60min",
    "reduced_variability_minutes",
    "increased_variability_minutes",
    "n_variable_60min",
    "n_prolonged_60min",
    "n_late_60min",
    "late_or_prolonged_span_minutes",
    "longest_decel_minutes",
    "tachycardia_minutes",
    "bradycardia_minutes",
    "usable_uc_minutes",
    "n_contractions_60min",
    "deceleration_share",
    "n_repetitive_late_or_prolonged",
    "repetitive_late_or_prolonged",
)
CLASS_ORDER = ("normal", "suspicious", "pathological")
N_SPLITS = 5
N_REPEATS = 10
SEED = 0


def _as_float(value: object) -> float:
    if value is None:
        return float("nan")
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    return float(value)


def load_dev_matrix() -> tuple[list[str], np.ndarray, list[str]]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    record_ids = eligible_dev_ids()
    rows = []
    labels = []
    for record_id in record_ids:
        payload = sanitize_tool_result("compute_features", compute_features(record_id))
        rows.append([_as_float(payload.get(name)) for name in FEATURE_NAMES])
        labels.append(str(table[record_id]["eval_step2"]["consensus"]))
        load_record(raw / record_id)
    return record_ids, np.asarray(rows, dtype=float), labels


def _models() -> dict[str, Pipeline]:
    return {
        "logistic_regression": Pipeline(
            [
                ("impute", SimpleImputer(strategy="median")),
                ("scale", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        class_weight="balanced",
                        max_iter=2000,
                        random_state=SEED,
                    ),
                ),
            ]
        ),
        "small_tree": Pipeline(
            [
                ("impute", SimpleImputer(strategy="median")),
                (
                    "model",
                    DecisionTreeClassifier(
                        max_depth=3,
                        min_samples_leaf=5,
                        class_weight="balanced",
                        random_state=SEED,
                    ),
                ),
            ]
        ),
    }


def _fold_scores(y_true: list[str], y_pred: list[str]) -> dict[str, float]:
    recall = class_recall(y_true, y_pred)
    far = pathological_false_alarm_rate(y_true, y_pred)
    return {
        "balanced_accuracy": balanced_accuracy(y_true, y_pred),
        "pathological_recall": recall["pathological"],
        "pathological_false_alarm_rate": float(far) if far is not None else float("nan"),
    }


def evaluate_model(name: str, model: Pipeline, features: np.ndarray, labels: list[str]) -> dict[str, Any]:
    splitter = RepeatedStratifiedKFold(n_splits=N_SPLITS, n_repeats=N_REPEATS, random_state=SEED)
    y = np.asarray(labels)
    fold_rows = []
    for fold_index, (train_idx, test_idx) in enumerate(splitter.split(features, y)):
        fitted = model.fit(features[train_idx], y[train_idx])
        pred = fitted.predict(features[test_idx]).tolist()
        truth = y[test_idx].tolist()
        scores = _fold_scores(truth, pred)
        scores["fold"] = fold_index
        fold_rows.append(scores)
    def spread(key: str) -> dict[str, float]:
        values = np.asarray([row[key] for row in fold_rows], dtype=float)
        return {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)),
            "min": float(np.min(values)),
            "max": float(np.max(values)),
        }

    return {
        "model": name,
        "n_records": len(labels),
        "n_splits": N_SPLITS,
        "n_repeats": N_REPEATS,
        "seed": SEED,
        "balanced_accuracy": spread("balanced_accuracy"),
        "pathological_recall": spread("pathological_recall"),
        "pathological_false_alarm_rate": spread("pathological_false_alarm_rate"),
        "folds": fold_rows,
    }


def main() -> None:
    require_inputs4()
    _ids, features, labels = load_dev_matrix()
    report = {
        "n_eligible_dev": len(labels),
        "class_counts": {name: labels.count(name) for name in CLASS_ORDER},
        "feature_names": list(FEATURE_NAMES),
        "models": [evaluate_model(name, model, features, labels) for name, model in _models().items()],
    }
    out = repo_root() / "evals" / "results" / "feature_ceiling_dev_inputs4.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    out.write_text(json.dumps(report, indent=2) + "\n")
    summary = {
        "n_eligible_dev": report["n_eligible_dev"],
        "class_counts": report["class_counts"],
        "models": [
            {
                "model": row["model"],
                "balanced_accuracy": row["balanced_accuracy"],
                "pathological_recall": row["pathological_recall"],
                "pathological_false_alarm_rate": row["pathological_false_alarm_rate"],
            }
            for row in report["models"]
        ],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
