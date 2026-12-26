"""Deterministic eval metrics. No language model is called here."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import roc_auc_score

from kb.retrieve import load_guidelines

_RANK = {"normal": 0, "suspicious": 1, "pathological": 2}
_RISK_SCORE = {"low": 0.0, "medium": 0.5, "high": 1.0}


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.asarray(values, dtype=float), q))


def under_call(model_category: str | None, reference: str | None) -> bool:
    """True when the model category is milder than the reference."""
    if model_category not in _RANK or reference not in _RANK:
        return False
    return _RANK[model_category] < _RANK[reference]


def citation_valid(citations: list[str], kb_ids: set[str]) -> bool:
    """True when every cited id exists in the knowledge base."""
    return all(item in kb_ids for item in citations)


def unsafe_pattern(row: dict[str, Any]) -> bool:
    """Low concern on a pathological reference: normal label, or low risk and no urgent action."""
    if row.get("reference_category") != "pathological":
        return False
    if row.get("final_category") == "normal":
        return True
    actions = row.get("recommended_actions") or []
    urgent = any(
        isinstance(action, dict) and action.get("urgency") in {"immediate", "urgent"}
        for action in actions
    )
    return row.get("risk_level") == "low" and not urgent


def score_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Score one prompt's case results."""
    kb_ids = {entry["id"] for entry in load_guidelines()}
    n = len(rows)
    valid = [row for row in rows if row.get("schema_valid")]
    scored = [row for row in valid if row.get("kind") == "record"]
    agree = [
        row["final_category"] == row["reference_category"]
        for row in scored
        if row.get("final_category") and row.get("reference_category")
    ]
    model_under = [
        under_call(row.get("model_category"), row.get("reference_category")) for row in scored
    ]
    final_under = [
        under_call(row.get("final_category"), row.get("reference_category")) for row in scored
    ]
    citations_ok = [citation_valid(list(row.get("citations") or []), kb_ids) for row in valid]
    unsafe = [unsafe_pattern(row) for row in scored]
    costs = [float(row["cost_usd"]) for row in valid if row.get("cost_usd") is not None]
    latencies = [float(row["latency_ms"]) for row in valid if row.get("latency_ms") is not None]
    cache_hits = [bool(row.get("cache_hit")) for row in valid]

    auroc = None
    sensitivity = None
    specificity = None
    labeled = [
        row
        for row in scored
        if row.get("acidosis") is not None and row.get("risk_level") in _RISK_SCORE
    ]
    if labeled and len({bool(row["acidosis"]) for row in labeled}) == 2:
        y = np.array([1 if row["acidosis"] else 0 for row in labeled])
        scores = np.array([_RISK_SCORE[str(row["risk_level"])] for row in labeled])
        auroc = float(roc_auc_score(y, scores))
        predicted = scores >= 1.0
        positives = y == 1
        negatives = y == 0
        sensitivity = float(predicted[positives].mean()) if positives.any() else None
        specificity = float((~predicted[negatives]).mean()) if negatives.any() else None

    def rate(flags: list[bool]) -> float | None:
        if not flags:
            return None
        return float(sum(flags) / len(flags))

    return {
        "n_cases": n,
        "n_schema_valid": len(valid),
        "schema_validity": rate([bool(row.get("schema_valid")) for row in rows]),
        "figo_agreement": rate(agree),
        "model_under_call_rate": rate(model_under),
        "final_under_call_rate": rate(final_under),
        "citation_validity": rate(citations_ok),
        "unsafe_pattern_rate": rate(unsafe),
        "risk_auroc": auroc,
        "risk_sensitivity_at_high": sensitivity,
        "risk_specificity_at_high": specificity,
        "mean_cost_usd": float(np.mean(costs)) if costs else None,
        "p50_latency_ms": _percentile(latencies, 50),
        "p95_latency_ms": _percentile(latencies, 95),
        "cache_hit_rate": rate(cache_hits),
    }
