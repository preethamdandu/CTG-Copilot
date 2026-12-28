"""The simple model that chooses the category in v6. The language model never does.

Plan and rules: the addenda of 2026-12-27 in evals/PROTOCOL.md. The file is fitted by
evals/train_category_model.py. Research and education only — not medical advice.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import joblib
import numpy as np

from ctg.config import load_config, repo_root
from ctg.decel_features import NEW_FEATURE_NAMES, deceleration_features
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from mcp_server.server import feature_payload

CATEGORIES = ("normal", "suspicious", "pathological")
TOOL_FEATURES = (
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
COLUMNS = (*TOOL_FEATURES, *NEW_FEATURE_NAMES)
MODEL_PATH = repo_root() / "evals" / "results" / "category_model_v6.joblib"
DOUBT_MARGIN = 0.15
N_FACTORS = 6


def model_values(record_id: str) -> dict[str, float]:
    """The 33 inputs. A value that was not measured is NaN."""
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    tool = feature_payload(
        record_id, record.fhr, record.uc, record.fs, input_version="inputs-5", metadata=record.metadata
    )
    shape = deceleration_features(record.fhr, record.uc, record.fs, end)
    row = {name: math.nan if tool[name] is None else float(tool[name]) for name in TOOL_FEATURES}
    return row | {name: float(shape[name]) for name in NEW_FEATURE_NAMES}


def doubt_reasons(probabilities: dict[str, float], values: dict[str, float]) -> list[str]:
    """Set by code. The language model can add doubt but not remove these."""
    top, second = sorted(probabilities.values(), reverse=True)[:2]
    reasons = []
    if top - second < DOUBT_MARGIN:
        reasons.append("The two highest class probabilities are close.")
    if math.isnan(values["baseline_bpm"]):
        reasons.append("The last 10 minutes have no usable signal.")
    return reasons


def _shown(name: str, value: float) -> float | int | bool | None:
    """The value as the tools show it."""
    if math.isnan(value):
        return None
    if name == "repetitive_late_or_prolonged":
        return bool(value)
    return int(value) if name.startswith("n_") else round(value, 3)


def decide(values: dict[str, float], model: dict[str, Any]) -> dict[str, Any]:
    """The category, class probabilities, doubt, and the inputs that moved the answer most.

    ``influence`` is the drop in the chosen category's probability when one input is replaced
    by its median in the training records. It describes the model, not a clinical cause.
    """
    row = np.asarray([[values[name] for name in COLUMNS]])
    pipeline = model["pipeline"]
    classes = [str(c) for c in pipeline.classes_]
    chance = pipeline.predict_proba(row)[0]
    category = classes[int(np.argmax(chance))]
    swapped = np.repeat(row, len(COLUMNS), axis=0)
    np.fill_diagonal(swapped, model["medians"])
    influence = chance.max() - pipeline.predict_proba(swapped)[:, classes.index(category)]
    order = np.argsort(-np.abs(influence), kind="stable")[:N_FACTORS]
    probabilities = {name: round(float(chance[classes.index(name)]), 3) for name in CATEGORIES}
    reasons = doubt_reasons({name: float(chance[classes.index(name)]) for name in CATEGORIES}, values)
    return {
        "category": category,
        "class_probabilities": probabilities,
        "doubt_from_code": bool(reasons),
        "doubt_from_code_reasons": reasons,
        "main_model_inputs": [
            {
                "field": COLUMNS[k],
                "value": _shown(COLUMNS[k], float(row[0, k])),
                "typical_value": round(float(model["medians"][k]), 3),
                "influence": round(float(influence[k]), 3),
            }
            for k in order
            if round(float(influence[k]), 3) != 0
        ],
        "deceleration_shape": {name: _shown(name, values[name]) for name in NEW_FEATURE_NAMES},
    }


@lru_cache(maxsize=1)
def load_category_model() -> dict[str, Any]:
    model = joblib.load(MODEL_PATH)
    if model["columns"] != list(COLUMNS):
        raise ValueError("the saved model uses other inputs")
    return model
