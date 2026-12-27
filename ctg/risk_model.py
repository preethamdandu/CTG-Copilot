"""Logistic regression for acidosis (pH at or below a config threshold).

Each CTU-UHB record is one delivery, so one row is one patient. Stratified
K-fold therefore splits patients, not repeated samples from the same trace.
pH and other outcome fields are the label only. They are not columns of the
design matrix. Reported AUROC uses out-of-fold probabilities, not predictions
from a model that has already seen that row. The saved joblib is fit on all
used rows afterwards and is for later inference; it is not the source of the
AUROC.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ctg import DISCLAIMER
from ctg.config import load_config, repo_root
from ctg.download import local_record_ids
from ctg.features import PROLONGED_SECONDS_INPUTS4, FeatureSet, compute_model_features
from ctg.load import load_record
from ctg.window import stage_two_end_sample

FEATURE_COLUMNS = [
    "baseline_bpm",
    "stv_ms",
    "variability_bpm",
    "n_accelerations",
    "n_early",
    "n_late",
    "n_variable",
    "n_prolonged",
    "invalid_fraction",
    "entropy_bits",
]

# The first saved recipe: one 10-minute window, no entropy. Fixed for inputs-5.
WINDOW_FEATURE_COLUMNS = [column for column in FEATURE_COLUMNS if column != "entropy_bits"]

# Header fields that describe the delivery, not the trace. They must never
# enter FEATURE_COLUMNS.
DELIVERY_COLUMNS = ("deliv_type", "delivery_type")

OUTCOME_COLUMNS = ("ph", "bdecf", "pco2", "be", "apgar1", "apgar5")

ESTIMATOR_NAME = "sklearn.linear_model.LogisticRegression"


def assert_no_outcome_features(columns: list[str] | tuple[str, ...]) -> None:
    """Raise if a label column is being used as a feature."""
    banned = sorted(set(columns) & (set(OUTCOME_COLUMNS) | set(DELIVERY_COLUMNS)))
    if banned:
        raise ValueError(f"outcome or delivery columns cannot be model features: {banned}")


def design_matrix(frame: pd.DataFrame, columns: list[str] = FEATURE_COLUMNS) -> pd.DataFrame:
    """Return the feature columns in a fixed order.

    Columns outside ``columns``, including pH, are ignored.
    """
    assert_no_outcome_features(columns)
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"feature table is missing columns: {missing}")
    return frame.loc[:, columns].astype(float)


def make_pipeline(class_weight: str | None, random_state: int) -> Pipeline:
    """Scaler plus logistic regression. The scaler is inside the pipeline so each fold fits its own."""
    if class_weight == "none":
        class_weight = None
    classifier = LogisticRegression(
        class_weight=class_weight,
        max_iter=1000,
        random_state=random_state,
        solver="lbfgs",
    )
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", classifier),
        ]
    )


def stratified_fold_ids(y: np.ndarray, n_splits: int, random_state: int) -> np.ndarray:
    """Return the test-fold index of each row. Every row appears in one test fold."""
    labels = np.asarray(y)
    if np.unique(labels).size < 2:
        raise ValueError("stratified CV needs both classes")
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    assignments = np.full(labels.shape[0], -1, dtype=int)
    placeholder = np.zeros(labels.shape[0])
    for fold, (_, test_index) in enumerate(splitter.split(placeholder, labels)):
        assignments[test_index] = fold
    if np.any(assignments < 0):
        raise RuntimeError("a row was not assigned to a test fold")
    return assignments


def out_of_fold_probability(
    features: pd.DataFrame,
    y: np.ndarray,
    n_splits: int,
    random_state: int,
    class_weight: str | None,
) -> np.ndarray:
    """Probability of the positive class for each row, from the fold that held it out."""
    pipeline = make_pipeline(class_weight=class_weight, random_state=random_state)
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    predicted = cross_val_predict(
        pipeline,
        features,
        y,
        cv=splitter,
        method="predict_proba",
    )
    return np.asarray(predicted[:, 1], dtype=float)


def auroc_with_ci(
    y: np.ndarray,
    probability: np.ndarray,
    n_bootstrap: int,
    random_state: int,
) -> tuple[float, float, float]:
    """AUROC of ``probability`` and a percentile bootstrap 95% interval.

    Resamples that contain only one class are skipped. The interval is the
    2.5th and 97.5th percentiles of the bootstrap AUROCs.
    """
    labels = np.asarray(y).astype(int)
    scores = np.asarray(probability, dtype=float)
    if np.unique(labels).size < 2:
        raise ValueError("AUROC needs both classes")
    point = float(roc_auc_score(labels, scores))
    rng = np.random.default_rng(random_state)
    boot: list[float] = []
    n_rows = labels.shape[0]
    for _ in range(n_bootstrap):
        index = rng.integers(0, n_rows, size=n_rows)
        if np.unique(labels[index]).size < 2:
            continue
        boot.append(float(roc_auc_score(labels[index], scores[index])))
    if len(boot) < max(100, n_bootstrap // 2):
        raise RuntimeError(f"only {len(boot)} bootstrap resamples had both classes")
    low, high = (float(value) for value in np.quantile(boot, [0.025, 0.975]))
    return point, low, high


def featurize_directory(raw_dir: Path) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    """Compute features for every local record.

    pH is copied onto the frame after feature extraction so it can be used
    as a label. :func:`compute_features` never receives it.
    """
    rows: list[dict[str, object]] = []
    excluded: list[dict[str, str]] = []
    for record_id in local_record_ids(raw_dir):
        try:
            record = load_record(raw_dir / record_id)
            features = compute_model_features(record.fhr, record.uc, record.fs)
        except (OSError, ValueError) as exc:
            excluded.append({"record_id": record_id, "reason": str(exc)})
            continue
        row = dict(features)
        ph = record.metadata.get("ph")
        if not isinstance(ph, (int, float)) or not np.isfinite(row["stv_ms"]):
            excluded.append({"record_id": record_id, "reason": "missing pH or STV"})
            continue
        row["record_id"] = record_id
        row["ph"] = float(ph)
        rows.append(row)
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame = frame.sort_values("record_id").reset_index(drop=True)
    return frame, excluded


def train_from_frame(
    frame: pd.DataFrame,
    ph_threshold: float,
    n_splits: int,
    random_state: int,
    n_bootstrap: int,
    class_weight: str | None,
    estimator_name: str,
    columns: list[str] = FEATURE_COLUMNS,
) -> dict[str, object]:
    """Cross-validate and fit a logistic regression. Returns metrics and the fitted pipeline."""
    if estimator_name != ESTIMATOR_NAME:
        raise ValueError(
            f"config risk_model.estimator must be {ESTIMATOR_NAME}, got {estimator_name}"
        )
    if frame["record_id"].duplicated().any():
        raise ValueError("more than one row for a record id; refusing to split inside a patient")
    if frame["ph"].isna().any():
        raise ValueError("ph label is missing for at least one training row")
    labels = (frame["ph"].astype(float) <= ph_threshold).astype(int).to_numpy()
    if np.unique(labels).size < 2:
        raise ValueError("training labels contain only one class")
    features = design_matrix(frame, columns)
    folds = stratified_fold_ids(labels, n_splits=n_splits, random_state=random_state)
    probability = out_of_fold_probability(
        features,
        labels,
        n_splits=n_splits,
        random_state=random_state,
        class_weight=class_weight,
    )
    auroc, low, high = auroc_with_ci(
        labels,
        probability,
        n_bootstrap=n_bootstrap,
        random_state=random_state,
    )
    pipeline = make_pipeline(class_weight=class_weight, random_state=random_state)
    pipeline.fit(features, labels)
    oof_rows = [
        {
            "record_id": str(record_id),
            "ph": float(ph),
            "label": int(label),
            "oof_probability": float(score),
            "fold": int(fold),
        }
        for record_id, ph, label, score, fold in zip(
            frame["record_id"], frame["ph"], labels, probability, folds, strict=True
        )
    ]
    metrics: dict[str, object] = {
        "disclaimer": DISCLAIMER,
        "task": "acidosis",
        "positive_definition": f"umbilical_artery_ph <= {ph_threshold}",
        "ph_threshold": ph_threshold,
        "estimator": estimator_name,
        "class_weight": class_weight,
        "features": list(columns),
        "outcome_columns_not_used_as_features": list(OUTCOME_COLUMNS),
        "patient_level": "one row per CTU-UHB record (one delivery)",
        "cv": {
            "type": "StratifiedKFold",
            "n_splits": n_splits,
            "shuffle": True,
            "random_state": random_state,
        },
        "n_used": int(len(frame)),
        "n_positive": int(labels.sum()),
        "n_negative": int((labels == 0).sum()),
        "auroc": auroc,
        "auroc_ci95": [low, high],
        "auroc_source": "out_of_fold_predictions",
        "n_bootstrap": n_bootstrap,
        "bootstrap_seed": random_state,
        "oof": oof_rows,
    }
    return {"metrics": metrics, "pipeline": pipeline, "features": features, "labels": labels}


def predict_probability(model: dict[str, object], features: FeatureSet | dict[str, object]) -> float:
    """Positive-class probability from a payload written by :func:`save_model`."""
    pipeline = model["pipeline"]
    columns = list(model["feature_columns"])
    assert_no_outcome_features(columns)
    if isinstance(features, FeatureSet):
        values = features.as_dict()
    else:
        values = features
    row = pd.DataFrame([{column: float(values[column]) for column in columns}])
    probability = pipeline.predict_proba(row)[0, 1]
    return float(probability)


def save_model(payload: dict[str, object], path: Path) -> None:
    """Write the fitted pipeline and the column list."""
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(payload, path)


def load_model(path: Path) -> dict[str, object]:
    """Load a payload written by :func:`save_model`."""
    loaded = joblib.load(path)
    if not isinstance(loaded, dict) or "pipeline" not in loaded:
        raise ValueError(f"{path} is not a risk-model payload")
    return loaded


def _resolve(path: Path) -> Path:
    return path if path.is_absolute() else repo_root() / path


def featurize_inputs4_directory(raw_dir: Path) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    """Compute inputs-4 risk features on the 60 minutes ending at Pos. II.st."""
    rows: list[dict[str, object]] = []
    excluded: list[dict[str, str]] = []
    for record_id in local_record_ids(raw_dir):
        try:
            record = load_record(raw_dir / record_id)
            end = stage_two_end_sample(record.metadata, int(record.fhr.size))
            features = compute_model_features(
                record.fhr,
                record.uc,
                record.fs,
                end=end,
                prolonged_seconds=PROLONGED_SECONDS_INPUTS4,
            )
        except (OSError, ValueError) as exc:
            excluded.append({"record_id": record_id, "reason": str(exc)})
            continue
        row = dict(features)
        ph = record.metadata.get("ph")
        if not isinstance(ph, (int, float)) or not np.isfinite(row["stv_ms"]):
            excluded.append({"record_id": record_id, "reason": "missing pH or STV"})
            continue
        row["record_id"] = record_id
        row["ph"] = float(ph)
        rows.append(row)
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame = frame.sort_values("record_id").reset_index(drop=True)
    return frame, excluded


def run_inputs4_training(config: dict | None = None) -> dict[str, object]:
    """Train the inputs-4 acidosis model and write new result files."""
    cfg = config if config is not None else load_config()
    raw_dir = _resolve(Path(cfg["data"]["raw_dir"]))
    results_path = _resolve(Path(cfg["risk_model"]["inputs4_results_json"]))
    model_path = _resolve(Path(cfg["risk_model"]["inputs4_model_path"]))
    if results_path.exists() or model_path.exists():
        raise FileExistsError("refusing to overwrite existing inputs-4 risk-model files")
    frame, excluded = featurize_inputs4_directory(raw_dir)
    if frame.empty:
        raise RuntimeError(f"no usable inputs-4 records under {raw_dir}")
    trained = train_from_frame(
        frame,
        ph_threshold=float(cfg["acidosis"]["ph_threshold"]),
        n_splits=int(cfg["risk_model"]["n_splits"]),
        random_state=int(cfg["risk_model"]["random_state"]),
        n_bootstrap=int(cfg["risk_model"]["n_bootstrap"]),
        class_weight=cfg["risk_model"]["class_weight"],
        estimator_name=str(cfg["risk_model"]["estimator"]),
    )
    metrics = trained["metrics"]
    assert isinstance(metrics, dict)
    metrics["n_excluded"] = len(excluded)
    metrics["excluded"] = excluded
    metrics["input_version"] = "inputs-4"
    metrics["model_version"] = str(cfg["risk_model"]["inputs4_version"])
    metrics["feature_recipe"] = (
        "mean of up to three consecutive 10-minute windows ending at Pos. II.st., "
        "plus Shannon entropy of the FHR histogram"
    )
    metrics["auroc_source"] = "out_of_fold_predictions"
    for row in metrics.get("oof") or []:
        row.pop("ph", None)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(metrics, indent=2) + "\n")
    save_model(
        {
            "pipeline": trained["pipeline"],
            "feature_columns": list(FEATURE_COLUMNS),
            "ph_threshold": float(cfg["acidosis"]["ph_threshold"]),
            "estimator": str(cfg["risk_model"]["estimator"]),
            "input_version": "inputs-4",
            "auroc_source": "not this file; see risk_model_inputs4.json out-of-fold AUROC",
        },
        model_path,
    )
    return metrics


def refuse_locked_training_ids(record_ids: list[str]) -> None:
    """Raise unless every id is in the development split."""
    splits = repo_root() / "evals" / "splits"
    dev = set((splits / "dev_record_ids.txt").read_text().split())
    locked = set((splits / "test_record_ids.txt").read_text().split())
    ids = {str(record_id) for record_id in record_ids}
    if ids & locked:
        raise ValueError(f"{len(ids & locked)} locked records in the training data")
    if ids - dev:
        raise ValueError(f"{len(ids - dev)} training records are not in the development split")


def featurize_inputs5_dev(raw_dir: Path) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    """The nine inputs-5 10-minute fields for the development records. No other file is read."""
    from ctg.inputs5 import short_window_fields

    record_ids = (repo_root() / "evals" / "splits" / "dev_record_ids.txt").read_text().split()
    refuse_locked_training_ids(record_ids)
    rows: list[dict[str, object]] = []
    excluded: list[dict[str, str]] = []
    for record_id in sorted(record_ids):
        try:
            record = load_record(raw_dir / record_id)
            end = stage_two_end_sample(record.metadata, int(record.fhr.size))
            fields = short_window_fields(record.fhr, record.uc, record.fs, end)
        except (OSError, ValueError) as exc:
            excluded.append({"record_id": record_id, "reason": str(exc)})
            continue
        ph = record.metadata.get("ph")
        row = {column: fields[column] for column in WINDOW_FEATURE_COLUMNS}
        if missing_features(row):
            excluded.append({"record_id": record_id, "reason": "missing 10-minute features"})
        elif not isinstance(ph, (int, float)) or not np.isfinite(ph):
            excluded.append({"record_id": record_id, "reason": "missing pH"})
        else:
            rows.append({**row, "record_id": record_id, "ph": float(ph)})
    return pd.DataFrame(rows), excluded


def missing_features(features: dict[str, object]) -> list[str]:
    """Names of the nine features that are null or not finite."""
    return [
        column
        for column in WINDOW_FEATURE_COLUMNS
        if features.get(column) is None or not np.isfinite(float(features[column]))
    ]


def run_inputs5_dev_training(config: dict | None = None) -> dict[str, object]:
    """Fit the fixed nine-feature recipe on development records only and write new files."""
    cfg = config if config is not None else load_config()
    risk = cfg["risk_model"]
    results_path = _resolve(Path(risk["inputs5_results_json"]))
    model_path = _resolve(Path(risk["inputs5_model_path"]))
    if results_path.exists() or model_path.exists():
        raise FileExistsError("refusing to overwrite existing inputs-5 risk-model files")
    frame, excluded = featurize_inputs5_dev(_resolve(Path(cfg["data"]["raw_dir"])))
    refuse_locked_training_ids(list(frame["record_id"]))
    trained = train_from_frame(
        frame,
        ph_threshold=float(cfg["acidosis"]["ph_threshold"]),
        n_splits=int(risk["n_splits"]),
        random_state=int(risk["random_state"]),
        n_bootstrap=int(risk["n_bootstrap"]),
        class_weight=risk["class_weight"],
        estimator_name=str(risk["estimator"]),
        columns=WINDOW_FEATURE_COLUMNS,
    )
    metrics = trained["metrics"]
    assert isinstance(metrics, dict)
    for row in metrics["oof"]:
        row.pop("ph", None)
    metrics.update(
        {
            "input_version": "inputs-5",
            "model_version": str(risk["inputs5_version"]),
            "training_split": "development records only",
            "n_excluded": len(excluded),
            "excluded": excluded,
            "feature_recipe": "the nine inputs-5 fields of the last 10 minutes before Pos. II.st.",
        }
    )
    save_model(
        {
            "pipeline": trained["pipeline"],
            "feature_columns": list(WINDOW_FEATURE_COLUMNS),
            "ph_threshold": float(cfg["acidosis"]["ph_threshold"]),
            "estimator": str(risk["estimator"]),
            "input_version": "inputs-5",
            "training_split": "development records only",
            "training_record_ids": list(frame["record_id"]),
            "auroc_source": "not this file; see risk_model_inputs5_dev.json out-of-fold AUROC",
        },
        model_path,
    )
    results_path.write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


def run_training(config: dict | None = None) -> dict[str, object]:
    """Featurize the configured raw directory, evaluate, and write the JSON and joblib."""
    cfg = config if config is not None else load_config()
    raw_dir = _resolve(Path(cfg["data"]["raw_dir"]))
    features_path = _resolve(Path(cfg["data"]["features_parquet"]))
    results_path = _resolve(Path(cfg["risk_model"]["results_json"]))
    model_path = _resolve(Path(cfg["risk_model"]["model_path"]))
    on_disk = local_record_ids(raw_dir)
    frame, excluded = featurize_directory(raw_dir)
    if frame.empty:
        raise RuntimeError(f"no usable records under {raw_dir}")
    features_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(features_path, index=False)
    trained = train_from_frame(
        frame,
        ph_threshold=float(cfg["acidosis"]["ph_threshold"]),
        n_splits=int(cfg["risk_model"]["n_splits"]),
        random_state=int(cfg["risk_model"]["random_state"]),
        n_bootstrap=int(cfg["risk_model"]["n_bootstrap"]),
        class_weight=cfg["risk_model"]["class_weight"],
        estimator_name=str(cfg["risk_model"]["estimator"]),
    )
    metrics = trained["metrics"]
    assert isinstance(metrics, dict)
    metrics["n_records_on_disk"] = len(on_disk)
    metrics["n_excluded"] = len(excluded)
    metrics["excluded"] = excluded
    metrics["feature_recipe"] = (
        "mean of up to three consecutive 10-minute windows, "
        "plus Shannon entropy of the FHR histogram"
    )
    metrics["reference_category_window"] = "up to 60 minutes ending with the feature window"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(metrics, indent=2) + "\n")
    save_model(
        {
            "pipeline": trained["pipeline"],
            "feature_columns": list(FEATURE_COLUMNS),
            "ph_threshold": float(cfg["acidosis"]["ph_threshold"]),
            "estimator": str(cfg["risk_model"]["estimator"]),
            "auroc_source": "not this file; see risk_model.json out-of-fold AUROC",
        },
        model_path,
    )
    return metrics


def main() -> None:
    """Train from config.yaml and print the out-of-fold AUROC."""
    metrics = run_training()
    low, high = metrics["auroc_ci95"]
    print(
        f"n_used={metrics['n_used']} n_positive={metrics['n_positive']} "
        f"auroc={metrics['auroc']:.4f} ci95=[{low:.4f}, {high:.4f}]"
    )


if __name__ == "__main__":
    main()
