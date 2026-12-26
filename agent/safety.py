"""Raise a model category that is milder than the deterministic reference."""

from __future__ import annotations

from ctg.figo import Category

_RANK = {"normal": 0, "suspicious": 1, "pathological": 2}


def apply_safety_floor(model_category: str, reference_category: str) -> tuple[Category, bool]:
    """Return the final category and whether the reference raised it.

    Under-calling a more severe reference is the error this floor blocks.
    A model category that is already as severe as the reference is kept.
    """
    if model_category not in _RANK or reference_category not in _RANK:
        raise ValueError("category must be normal, suspicious, or pathological")
    if _RANK[model_category] < _RANK[reference_category]:
        return reference_category, True  # type: ignore[return-value]
    return model_category, False  # type: ignore[return-value]
