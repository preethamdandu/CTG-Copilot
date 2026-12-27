"""Deterministic eval metrics. No language model is called here."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    cohen_kappa_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from kb.retrieve import load_guidelines

_RANK = {"normal": 0, "suspicious": 1, "pathological": 2}
_RISK_SCORE = {"low": 0.0, "medium": 0.5, "high": 1.0}
_CATEGORIES = ("normal", "suspicious", "pathological")


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.asarray(values, dtype=float), q))


def under_call(model_category: str | None, reference: str | None) -> bool:
    """True when the model category is milder than the reference."""
    if model_category not in _RANK or reference not in _RANK:
        return False
    return _RANK[model_category] < _RANK[reference]


def over_call(model_category: str | None, reference: str | None) -> bool:
    """True when the model category is more severe than the reference."""
    if model_category not in _RANK or reference not in _RANK:
        return False
    return _RANK[model_category] > _RANK[reference]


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


def _model_risk(row: dict[str, Any]) -> str | None:
    """Risk metrics use the model's original risk, not a later floor."""
    value = row.get("model_risk_level", row.get("risk_level"))
    return str(value) if value in _RISK_SCORE else None


def score_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Score one prompt's case results."""
    kb_ids = {entry["id"] for entry in load_guidelines()}
    n = len(rows)
    valid = [row for row in rows if row.get("schema_valid")]
    scored = [row for row in valid if row.get("kind") == "record"]
    model_agree = [
        row.get("model_category") == row.get("reference_category")
        for row in scored
        if row.get("model_category") and row.get("reference_category")
    ]
    final_agree = [
        row.get("final_category") == row.get("reference_category")
        for row in scored
        if row.get("final_category") and row.get("reference_category")
    ]
    baseline_agree = [row.get("reference_category") == "suspicious" for row in scored]
    model_under = [
        under_call(row.get("model_category"), row.get("reference_category")) for row in scored
    ]
    final_under = [
        under_call(row.get("final_category"), row.get("reference_category")) for row in scored
    ]
    model_over = [
        over_call(row.get("model_category"), row.get("reference_category")) for row in scored
    ]
    final_over = [
        over_call(row.get("final_category"), row.get("reference_category")) for row in scored
    ]
    citations_ok = [citation_valid(list(row.get("citations") or []), kb_ids) for row in valid]
    unsafe = [unsafe_pattern(row) for row in scored]
    costs = [float(row["cost_usd"]) for row in valid if row.get("cost_usd") is not None]
    latencies = [float(row["latency_ms"]) for row in valid if row.get("latency_ms") is not None]
    cache_hits = [bool(row.get("cache_hit")) for row in valid]

    under_by_ref: dict[str, dict[str, float | None]] = {}
    over_by_ref: dict[str, dict[str, float | None]] = {}
    for category in _CATEGORIES:
        subset = [row for row in scored if row.get("reference_category") == category]
        under_by_ref[category] = {
            "n": len(subset),
            "model_only": rate_or_none(
                [under_call(row.get("model_category"), category) for row in subset]
            ),
            "final": rate_or_none(
                [under_call(row.get("final_category"), category) for row in subset]
            ),
        }
        over_by_ref[category] = {
            "n": len(subset),
            "model_only": rate_or_none(
                [over_call(row.get("model_category"), category) for row in subset]
            ),
            "final": rate_or_none(
                [over_call(row.get("final_category"), category) for row in subset]
            ),
        }

    auroc = None
    sensitivity = None
    specificity = None
    risk_labeled = [
        row
        for row in scored
        if row.get("acidosis") is not None and _model_risk(row) is not None
    ]
    if risk_labeled and len({bool(row["acidosis"]) for row in risk_labeled}) == 2:
        y = np.array([1 if row["acidosis"] else 0 for row in risk_labeled])
        scores = np.array([_RISK_SCORE[str(_model_risk(row))] for row in risk_labeled])
        auroc = float(roc_auc_score(y, scores))
        predicted = scores >= 1.0
        positives = y == 1
        negatives = y == 0
        sensitivity = float(predicted[positives].mean()) if positives.any() else None
        specificity = float((~predicted[negatives]).mean()) if negatives.any() else None

    def rate(flags: list[bool]) -> float | None:
        return rate_or_none(flags)

    model_only = rate(model_agree)
    final = rate(final_agree)
    labeled = [
        row
        for row in scored
        if row.get("reference_category") in _RANK
        and row.get("model_category") in _RANK
        and row.get("final_category") in _RANK
    ]
    y_true = [str(row["reference_category"]) for row in labeled]
    model_pred = [str(row["model_category"]) for row in labeled]
    floor_pred = [str(row["final_category"]) for row in labeled]
    protocol = {}
    protocol.update(score_label_pair(y_true, model_pred, "model_only"))
    protocol.update(score_label_pair(y_true, floor_pred, "after_floor"))
    return {
        "n_cases": n,
        "n_schema_valid": len(valid),
        "n_record_cases": len(scored),
        "schema_validity": rate([bool(row.get("schema_valid")) for row in rows]),
        "model_only_agreement": model_only,
        "after_floor_agreement": final,
        "final_agreement": final,
        "figo_agreement": final,
        "always_suspicious_baseline_agreement": rate(baseline_agree),
        "model_only_under_call_rate": rate(model_under),
        "after_floor_under_call_rate": rate(final_under),
        "model_under_call_rate": rate(model_under),
        "final_under_call_rate": rate(final_under),
        "after_floor_under_call_rate_note": "0 by construction (safety floor)",
        "final_under_call_rate_note": "0 by construction (safety floor)",
        "model_only_over_call_rate": rate(model_over),
        "after_floor_over_call_rate": rate(final_over),
        "model_over_call_rate": rate(model_over),
        "final_over_call_rate": rate(final_over),
        **protocol,
        "under_call_by_reference": under_by_ref,
        "over_call_by_reference": over_by_ref,
        "citation_validity": rate(citations_ok),
        "unsafe_pattern_rate": rate(unsafe),
        "unsafe_pattern_count": int(sum(unsafe)),
        "risk_auroc": auroc,
        "risk_sensitivity_at_high": sensitivity,
        "risk_specificity_at_high": specificity,
        "risk_score_source": "model_risk_level",
        "mean_cost_usd": float(np.mean(costs)) if costs else None,
        "p50_latency_ms": _percentile(latencies, 50),
        "p95_latency_ms": _percentile(latencies, 95),
        "cache_hit_rate": rate(cache_hits),
    }


def rate_or_none(flags: list[bool]) -> float | None:
    if not flags:
        return None
    return float(sum(flags) / len(flags))


def _label_ids(labels: list[str]) -> np.ndarray:
    return np.asarray([_RANK[label] for label in labels], dtype=int)


def balanced_accuracy(y_true: list[str], y_pred: list[str]) -> float:
    """Mean of the three class recalls. Class order is normal, suspicious, pathological."""
    recalls = recall_score(
        _label_ids(y_true),
        _label_ids(y_pred),
        labels=[0, 1, 2],
        average=None,
        zero_division=0,
    )
    return float(np.mean(recalls))


def quadratic_weighted_kappa(y_true: list[str], y_pred: list[str]) -> float:
    """Quadratic weighted kappa with class order normal, suspicious, pathological."""
    return float(
        cohen_kappa_score(
            _label_ids(y_true),
            _label_ids(y_pred),
            weights="quadratic",
            labels=[0, 1, 2],
        )
    )


def class_recall(y_true: list[str], y_pred: list[str]) -> dict[str, float]:
    values = recall_score(
        _label_ids(y_true),
        _label_ids(y_pred),
        labels=[0, 1, 2],
        average=None,
        zero_division=0,
    )
    return {name: float(values[index]) for index, name in enumerate(_CATEGORIES)}


def class_precision(y_true: list[str], y_pred: list[str]) -> dict[str, float]:
    values = precision_score(
        _label_ids(y_true),
        _label_ids(y_pred),
        labels=[0, 1, 2],
        average=None,
        zero_division=0,
    )
    return {name: float(values[index]) for index, name in enumerate(_CATEGORIES)}


def confusion_counts(y_true: list[str], y_pred: list[str]) -> list[list[int]]:
    table = [[0, 0, 0] for _ in _CATEGORIES]
    for truth, pred in zip(y_true, y_pred, strict=True):
        table[_RANK[truth]][_RANK[pred]] += 1
    return table


def bootstrap_balanced_accuracy_ci(
    y_true: list[str],
    y_pred: list[str],
    *,
    n_bootstrap: int = 2000,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile bootstrap 95% interval for balanced accuracy."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    truth = np.asarray(y_true)
    pred = np.asarray(y_pred)
    scores = []
    for _ in range(n_bootstrap):
        index = rng.integers(0, n, size=n)
        scores.append(balanced_accuracy(truth[index].tolist(), pred[index].tolist()))
    low, high = np.percentile(np.asarray(scores, dtype=float), [2.5, 97.5])
    return float(low), float(high)


def pathological_false_alarm_rate(y_true: list[str], y_pred: list[str]) -> float | None:
    """Share of non-pathological records predicted pathological."""
    negatives = [pred == "pathological" for truth, pred in zip(y_true, y_pred, strict=True) if truth != "pathological"]
    return rate_or_none(negatives)


def score_label_pair(y_true: list[str], y_pred: list[str], prefix: str) -> dict[str, Any]:
    """Score one prediction column. ``prefix`` must be model_only or after_floor."""
    if prefix not in {"model_only", "after_floor"}:
        raise ValueError("metric prefix must be model_only or after_floor")
    if not y_true:
        return {
            f"{prefix}_balanced_accuracy": None,
            f"{prefix}_balanced_accuracy_ci95": None,
            f"{prefix}_quadratic_weighted_kappa": None,
            f"{prefix}_confusion": None,
            f"{prefix}_recall": None,
            f"{prefix}_precision": None,
            f"{prefix}_pathological_recall": None,
            f"{prefix}_pathological_false_alarm_rate": None,
        }
    recall = class_recall(y_true, y_pred)
    precision = class_precision(y_true, y_pred)
    low, high = bootstrap_balanced_accuracy_ci(y_true, y_pred)
    return {
        f"{prefix}_balanced_accuracy": balanced_accuracy(y_true, y_pred),
        f"{prefix}_balanced_accuracy_ci95": [low, high],
        f"{prefix}_quadratic_weighted_kappa": quadratic_weighted_kappa(y_true, y_pred),
        f"{prefix}_confusion": confusion_counts(y_true, y_pred),
        f"{prefix}_recall": recall,
        f"{prefix}_precision": precision,
        f"{prefix}_pathological_recall": recall["pathological"],
        f"{prefix}_pathological_false_alarm_rate": pathological_false_alarm_rate(y_true, y_pred),
    }


def score_with_failures(
    y_true: list[str],
    y_pred: list[str | None],
    prefix: str,
    *,
    n_bootstrap: int = 2000,
    seed: int = 0,
) -> dict[str, Any]:
    """Score every eligible record. A ``None`` prediction is a miss for its class.

    The bootstrap draws the same resamples as ``bootstrap_balanced_accuracy_ci``.
    """
    if prefix not in {"model_only", "after_floor"}:
        raise ValueError("metric prefix must be model_only or after_floor")
    if not y_true:
        raise ValueError("no records to score")
    truth = np.asarray([_RANK[label] for label in y_true], dtype=int)
    pred = np.asarray([-1 if label is None else _RANK[label] for label in y_pred], dtype=int)
    if truth.size != pred.size:
        raise ValueError("labels and predictions differ in length")

    def recalls(t: np.ndarray, p: np.ndarray) -> np.ndarray:
        counts = np.bincount(t, minlength=3)
        hits = np.bincount(t[t == p], minlength=3)
        return np.divide(hits, counts, out=np.zeros(3), where=counts > 0)

    rng = np.random.default_rng(seed)
    scores = []
    for _ in range(n_bootstrap):
        index = rng.integers(0, truth.size, size=truth.size)
        scores.append(float(recalls(truth[index], pred[index]).mean()))
    low, high = np.percentile(np.asarray(scores), [2.5, 97.5])
    recall = recalls(truth, pred)
    predicted = np.bincount(pred[pred >= 0], minlength=3)
    hits = np.bincount(truth[truth == pred], minlength=3)
    precision = np.divide(hits, predicted, out=np.zeros(3), where=predicted > 0)
    return {
        "n": int(truth.size),
        "n_failed": int((pred < 0).sum()),
        f"{prefix}_balanced_accuracy": float(recall.mean()),
        f"{prefix}_balanced_accuracy_ci95": [float(low), float(high)],
        f"{prefix}_recall": {name: float(recall[i]) for i, name in enumerate(_CATEGORIES)},
        f"{prefix}_precision": {name: float(precision[i]) for i, name in enumerate(_CATEGORIES)},
        f"{prefix}_pathological_recall": float(recall[2]),
        f"{prefix}_pathological_false_alarm_rate": rate_or_none((pred[truth != 2] == 2).tolist()),
    }
