"""The v6 category model: the fixed rule, no leak between folds, and doubt set by code."""

import math

import numpy as np
import pytest

from agent import category_model as cm
from evals import train_category_model as train
from evals.feature_ceiling import FEATURE_NAMES
from tests.label_files import needs


def _score(ba: float, recall: float = 0.5, alarms: float = 0.1) -> dict[str, float]:
    return {"balanced_accuracy": ba, "pathological_recall": recall, "false_alarm_rate": alarms}


def test_rule_prefers_the_simplest_within_a_hundredth_and_applies_the_limits() -> None:
    assert train.pick({"a": _score(0.595), "b": _score(0.60), "c": _score(0.58)}) == ("a", True)
    assert train.pick({"a": _score(0.55), "b": _score(0.60)}) == ("b", True)
    assert train.pick({"a": _score(0.70, recall=0.39), "b": _score(0.70, alarms=0.16), "c": _score(0.5)}) == ("c", True)
    assert train.pick({"a": _score(0.5, recall=0.1), "b": _score(0.6, recall=0.1)}) == ("b", False)


def test_inputs_are_the_planned_33_without_the_risk_score() -> None:
    assert cm.TOOL_FEATURES == FEATURE_NAMES
    assert len(cm.COLUMNS) == 33 and "probability_acidosis" not in cm.COLUMNS
    assert len(train.candidates()) == 9


def test_held_out_labels_do_not_reach_the_outer_fold(monkeypatch: pytest.MonkeyPatch) -> None:
    keep = {k: v for k, v in train.candidates().items() if not k.startswith("random")}
    monkeypatch.setattr(train, "candidates", lambda: keep)
    rng = np.random.default_rng(1)
    y = np.asarray(["normal", "suspicious", "pathological"] * 40)
    x = rng.normal(size=(120, 4)) + (y == "pathological")[:, None]
    tr, te = np.arange(90), np.arange(90, 120)
    changed = y.copy()
    changed[te] = "normal"
    first, second = (train.outer_fold((x, labels, tr, te)) for labels in (y, changed))
    assert first[0] == second[0]
    assert np.array_equal(first[2], second[2])


def test_half_b_is_refused() -> None:
    from ctg.sealed import HALF_B

    with pytest.raises(PermissionError):
        train.load_labels([sorted(HALF_B)[0]])


def test_code_marks_doubt() -> None:
    fine = {"baseline_bpm": 130.0}
    assert cm.doubt_reasons({"a": 0.6, "b": 0.3, "c": 0.1}, fine) == []
    assert len(cm.doubt_reasons({"a": 0.45, "b": 0.40, "c": 0.15}, fine)) == 1
    assert len(cm.doubt_reasons({"a": 0.45, "b": 0.40, "c": 0.15}, {"baseline_bpm": math.nan})) == 2


def test_decision_names_the_input_that_moved_it() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(150, len(cm.COLUMNS)))
    k = cm.COLUMNS.index("longest_decel_minutes")
    y = np.where(x[:, k] > 0.7, "pathological", np.where(x[:, k] > -0.3, "suspicious", "normal"))
    pipeline = train.candidates()["logistic_regression C=1.0"].fit(x, y)
    model = {"pipeline": pipeline, "medians": pipeline.named_steps["impute"].statistics_.tolist()}
    values = dict.fromkeys(cm.COLUMNS, 0.0) | {"longest_decel_minutes": 3.0, "stv_ms": math.nan}
    out = cm.decide(values, model)
    assert out["category"] == "pathological" and out["doubt_from_code"] is False
    assert out["main_model_inputs"][0]["field"] == "longest_decel_minutes"
    assert out["main_model_inputs"][0]["influence"] > 0
    assert sum(out["class_probabilities"].values()) == pytest.approx(1.0, abs=0.002)


@needs("category_model_v6.joblib")
def test_the_frozen_model_is_the_one_in_the_protocol_and_saw_no_half_b_record() -> None:
    import hashlib

    from ctg.config import repo_root
    from ctg.sealed import HALF_B

    digest = hashlib.sha256(cm.MODEL_PATH.read_bytes()).hexdigest()
    assert digest in (repo_root() / "evals" / "PROTOCOL.md").read_text()
    model = cm.load_category_model()
    assert len(model["training_record_ids"]) == 290
    assert HALF_B.isdisjoint(model["training_record_ids"])
