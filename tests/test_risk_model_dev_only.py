"""The inputs-5 risk score is fitted on development records only, with a fixed recipe."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from ctg.config import load_config, repo_root
from ctg.risk_model import load_model
from evals.run_evals import locked_test_ids


def _saved(key: str) -> Path:
    return repo_root() / load_config()["risk_model"][key]


def _dev_ids() -> set[str]:
    return set((repo_root() / "evals/splits/dev_record_ids.txt").read_text().split())


def test_training_refuses_a_locked_record() -> None:
    from ctg.risk_model import refuse_locked_training_ids

    refuse_locked_training_ids(["1004", "1007"])
    with pytest.raises(ValueError, match="locked"):
        refuse_locked_training_ids(["1004", sorted(locked_test_ids())[0]])


def test_no_locked_record_is_in_the_saved_training_data() -> None:
    metrics = json.loads(_saved("inputs5_results_json").read_text())
    model = load_model(_saved("inputs5_model_path"))
    scored = [row["record_id"] for row in metrics["oof"]]
    assert scored == model["training_record_ids"]
    assert len(set(scored)) == len(scored) == metrics["n_used"]
    assert not set(scored) & locked_test_ids()
    assert not {row["record_id"] for row in metrics["excluded"]} & locked_test_ids()
    assert set(scored) <= _dev_ids()


def test_the_scaler_saw_only_the_training_rows() -> None:
    model = load_model(_saved("inputs5_model_path"))
    scaler = model["pipeline"].named_steps["scaler"]
    assert np.all(scaler.n_samples_seen_ == len(model["training_record_ids"]))


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_recipe_is_the_original_nine_features_on_one_window() -> None:
    model = load_model(_saved("inputs5_model_path"))
    original = json.loads((repo_root() / "evals/results/risk_model_single_window.json").read_text())
    metrics = json.loads(_saved("inputs5_results_json").read_text())
    assert model["feature_columns"] == original["features"]
    assert len(original["features"]) == 9
    for key in ("estimator", "class_weight", "cv", "ph_threshold", "n_bootstrap", "bootstrap_seed"):
        assert metrics[key] == original[key], key


def test_saved_scores_do_not_carry_ph() -> None:
    metrics = json.loads(_saved("inputs5_results_json").read_text())
    assert all("ph" not in row for row in metrics["oof"])
