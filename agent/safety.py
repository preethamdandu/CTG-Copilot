"""Raise a model category that is milder than the deterministic reference."""

from __future__ import annotations

from typing import Any

from ctg.figo import Category
from kb.retrieve import load_guidelines

_RANK = {"normal": 0, "suspicious": 1, "pathological": 2}
_RISK_RANK = {"low": 0, "medium": 1, "high": 2}
_FLOOR_ACTION = {
    "pathological": {
        "guideline_id": "FIGO-2015-CLASS-PATHOLOGICAL",
        "urgency": "immediate",
    },
    "suspicious": {
        "guideline_id": "FIGO-2015-CLASS-SUSPICIOUS",
        "urgency": "urgent",
    },
}


def apply_safety_floor(model_category: str, reference_category: str) -> tuple[Category, bool]:
    """Return the final category and whether the reference raised it.

    Under-calling a more severe reference is the error this floor blocks.
    A model category that is already as severe as the reference is kept.
    An ``undetermined`` reference never changes the category.
    """
    if model_category in _RANK and reference_category == "undetermined":
        return model_category, False  # type: ignore[return-value]
    if model_category not in _RANK or reference_category not in _RANK:
        raise ValueError("category must be normal, suspicious, or pathological")
    if _RANK[model_category] < _RANK[reference_category]:
        return reference_category, True  # type: ignore[return-value]
    return model_category, False  # type: ignore[return-value]


def _guideline_action(guideline_id: str) -> str:
    for entry in load_guidelines():
        if entry["id"] == guideline_id:
            actions = entry.get("recommended_actions") or []
            if actions:
                return str(actions[0])
    raise ValueError(f"guideline entry is missing an action: {guideline_id}")


def apply_assessment_floor(
    *,
    model_category: str,
    reference_category: str,
    risk_level: str,
    actions: list[dict[str, Any]],
    citations: list[str],
) -> dict[str, Any]:
    """Raise category, risk, and actions when the model under-calls the reference."""
    final_category, overridden = apply_safety_floor(model_category, reference_category)
    final_risk = risk_level
    final_actions = [dict(action) for action in actions]
    final_citations = list(citations)
    if overridden and final_category == "pathological":
        final_risk = "high"
        urgent = any(action.get("urgency") in {"immediate", "urgent"} for action in final_actions)
        if not urgent:
            spec = _FLOOR_ACTION["pathological"]
            final_actions.append(
                {
                    "action": _guideline_action(spec["guideline_id"]),
                    "urgency": spec["urgency"],
                    "guideline_ids": [spec["guideline_id"]],
                }
            )
            if spec["guideline_id"] not in final_citations:
                final_citations.append(spec["guideline_id"])
    elif overridden and final_category == "suspicious":
        if _RISK_RANK.get(final_risk, -1) < _RISK_RANK["medium"]:
            final_risk = "medium"
    return {
        "figo_category": final_category,
        "risk_level": final_risk,
        "recommended_actions": final_actions,
        "citations": final_citations,
        "safety_override": overridden,
        "model_figo_category": model_category,
        "model_risk_level": risk_level,
        "model_recommended_actions": [dict(action) for action in actions],
    }
