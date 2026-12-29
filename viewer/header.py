"""Background and outcome from the public record header, as parsed by ctg/load.py."""

from __future__ import annotations

import math
from typing import Any

from ctg.load import DELIVERY_TYPE_LABELS

BACKGROUND_NUMBERS = {"gestation_weeks": "gest_weeks", "age": "age", "parity": "parity"}
BACKGROUND_FLAGS = {
    "diabetes": "diabetes",
    "hypertension": "hypertension",
    "preeclampsia": "preeclampsia",
    "fever": "pyrexia",
    "meconium": "meconium",
    "induced": "induced",
}
OUTCOME_NUMBERS = {"cord_ph": "ph", "apgar1": "apgar1", "apgar5": "apgar5", "birth_weight_g": "weight_g"}


def _number(value: object, negative: bool = False) -> int | float | None:
    """None when the header has no usable value. Only a base deficit may be negative."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
        return None
    return value if negative or value >= 0 else None


def background(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        **{name: _number(metadata.get(key)) for name, key in BACKGROUND_NUMBERS.items()},
        **{name: {0: False, 1: True}.get(metadata.get(key)) for name, key in BACKGROUND_FLAGS.items()},
    }


def outcome(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        **{name: _number(metadata.get(key)) for name, key in OUTCOME_NUMBERS.items()},
        "base_deficit": _number(metadata.get("bdecf"), negative=True),
        "delivery": DELIVERY_TYPE_LABELS.get(metadata.get("deliv_type")),
    }
