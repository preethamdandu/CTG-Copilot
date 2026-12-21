"""Patient-level CV, no outcome columns in the design matrix, AUROC interval."""

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from ctg.config import load_config
from ctg.risk_model import (
    FEATURE_COLUMNS,
    auroc_with_ci,
    design_matrix,
    stratified_fold_ids,
    train_from_frame,
)


def _toy_frame(seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n_neg, n_pos = 80, 20
    features = rng.normal(size=(n_neg + n_pos, len(FEATURE_COLUMNS)))
    features[:n_neg, 0] -= 2.5
    features[n_neg:, 0] += 2.5
    frame = pd.DataFrame(features, columns=FEATURE_COLUMNS)
    frame.insert(0, "record_id", [f"r{i:03d}" for i in range(n_neg + n_pos)])
    ph = np.concatenate([np.full(n_neg, 7.30), np.full(n_pos, 7.00)])
    frame["ph"] = ph
    return frame


def test_config_threshold_matches_the_plan() -> None:
    assert load_config()["acidosis"]["ph_threshold"] == 7.15


def test_delivery_type_never_enters_the_model_features() -> None:
    from ctg.risk_model import DELIVERY_COLUMNS

    for column in DELIVERY_COLUMNS:
        assert column not in FEATURE_COLUMNS
    frame = _toy_frame()
    frame["deliv_type"] = 1
    frame["delivery_type"] = "vaginal"
    first = design_matrix(frame)
    frame["deliv_type"] = 2
    frame["delivery_type"] = "cesarean"
    second = design_matrix(frame)
    pd.testing.assert_frame_equal(first, second)


def test_design_matrix_ignores_ph() -> None:
    frame = _toy_frame()
    frame["ph"] = 7.4
    first = design_matrix(frame)
    frame["ph"] = 6.9
    second = design_matrix(frame)
    pd.testing.assert_frame_equal(first, second)
    assert "ph" not in first.columns
    assert list(first.columns) == FEATURE_COLUMNS


def test_outcome_column_in_the_feature_list_is_rejected() -> None:
    from ctg.risk_model import assert_no_outcome_features

    with pytest.raises(ValueError, match="cannot be model features"):
        assert_no_outcome_features(["baseline_bpm", "ph"])


def test_each_patient_is_in_exactly_one_test_fold() -> None:
    frame = _toy_frame()
    labels = (frame["ph"] <= 7.15).astype(int).to_numpy()
    folds = stratified_fold_ids(labels, n_splits=5, random_state=0)
    assert sorted(np.unique(folds).tolist()) == [0, 1, 2, 3, 4]
    assert len(folds) == len(frame)
    for fold in range(5):
        held = labels[folds == fold]
        assert set(held.tolist()) == {0, 1}


def test_out_of_fold_auroc_and_interval_on_a_separable_toy_problem() -> None:
    frame = _toy_frame()
    trained = train_from_frame(
        frame,
        ph_threshold=7.15,
        n_splits=5,
        random_state=0,
        n_bootstrap=400,
        class_weight="balanced",
        estimator_name="sklearn.linear_model.LogisticRegression",
    )
    metrics = trained["metrics"]
    labels = (frame["ph"] <= 7.15).astype(int).to_numpy()
    scores = np.array([row["oof_probability"] for row in metrics["oof"]])
    assert roc_auc_score(labels, scores) == pytest.approx(metrics["auroc"])
    assert metrics["auroc"] > 0.9
    low, high = metrics["auroc_ci95"]
    assert 0.0 <= low <= metrics["auroc"] <= high <= 1.0
    assert metrics["auroc_source"] == "out_of_fold_predictions"
    assert trained["pipeline"].n_features_in_ == len(FEATURE_COLUMNS)
    assert "ph" not in list(getattr(trained["pipeline"], "feature_names_in_", []))


def test_auroc_interval_is_ordered() -> None:
    rng = np.random.default_rng(1)
    y = np.array([0, 1] * 40)
    scores = y + rng.normal(scale=0.2, size=y.shape)
    point, low, high = auroc_with_ci(y, scores, n_bootstrap=300, random_state=1)
    assert low <= point <= high
