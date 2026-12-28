"""Code's own statement of the category, what moved the model, and doubt.

These sentences are shown as written here. The language model only rewords them.
Research and education only — not medical advice.
"""

from __future__ import annotations

from typing import Any

# (name, unit). "last 10 minutes" and "60 minutes" are the two analysis windows.
LABELS = {
    "baseline_bpm": ("Baseline, last 10 minutes", "bpm"),
    "stv_ms": ("Short-term variability, last 10 minutes", "ms"),
    "variability_bpm": ("Variability, last 10 minutes", "bpm"),
    "n_accelerations": ("Accelerations, last 10 minutes", ""),
    "n_early": ("Early decelerations, last 10 minutes", ""),
    "n_late": ("Late decelerations, last 10 minutes", ""),
    "n_variable": ("Variable decelerations, last 10 minutes", ""),
    "n_prolonged": ("Prolonged decelerations, last 10 minutes", ""),
    "invalid_fraction": ("Share of missing signal, last 10 minutes", ""),
    "baseline_bpm_60min": ("Baseline, 60 minutes", "bpm"),
    "variability_bpm_60min": ("Variability, 60 minutes", "bpm"),
    "reduced_variability_minutes": ("Time with reduced variability", "minutes"),
    "increased_variability_minutes": ("Time with increased variability", "minutes"),
    "n_variable_60min": ("Variable decelerations, 60 minutes", ""),
    "n_prolonged_60min": ("Prolonged decelerations, 60 minutes", ""),
    "n_late_60min": ("Late decelerations, 60 minutes", ""),
    "late_or_prolonged_span_minutes": ("Time from first to last late or prolonged deceleration", "minutes"),
    "longest_decel_minutes": ("Longest deceleration", "minutes"),
    "tachycardia_minutes": ("Time with a fast heart rate", "minutes"),
    "bradycardia_minutes": ("Time with a slow heart rate", "minutes"),
    "usable_uc_minutes": ("Usable contraction signal", "minutes"),
    "n_contractions_60min": ("Contractions, 60 minutes", ""),
    "deceleration_share": ("Share of contractions followed by a concerning deceleration", ""),
    "n_repetitive_late_or_prolonged": ("Repeated late or prolonged decelerations", ""),
    "repetitive_late_or_prolonged": ("Late or prolonged decelerations repeat with most contractions", ""),
    "decel_depth_mean_bpm": ("Average depth of decelerations", "bpm"),
    "decel_duration_mean_seconds": ("Average length of decelerations", "seconds"),
    "decel_recovery_mean_seconds": ("Average recovery time after decelerations", "seconds"),
    "minutes_below_baseline": ("Time at least 15 bpm below baseline", "minutes"),
    "decel_variability_bpm": ("Variability inside decelerations", "bpm"),
    "half_change_baseline_bpm": ("Change in baseline, first to second half hour", "bpm"),
    "half_change_variability_bpm": ("Change in variability, first to second half hour", "bpm"),
    "half_change_minutes_below": ("Change in time below baseline, first to second half hour", "minutes"),
}


def shown(value: float | int | bool | None) -> str:
    if value is None:
        return "not measured"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"{value:.2f}".rstrip("0").rstrip(".") if value != round(value) else str(int(value))


def _reason(item: dict[str, Any], category: str) -> dict[str, Any]:
    name, unit = LABELS[item["field"]]
    typical = bool(item["typical_value"]) if isinstance(item["value"], bool) else item["typical_value"]
    towards = item["influence"] > 0
    size = f"{shown(item['value'])} {unit}".strip()
    return {
        "field": item["field"],
        "name": name,
        "value": item["value"],
        "typical_value": typical,
        "direction": "towards" if towards else "away",
        "text": f"{name}: {size} (typical {shown(typical)}). "
        f"This pushed the model {'towards' if towards else 'away from'} {category}.",
    }


def reasons(decision: dict[str, Any]) -> list[dict[str, Any]]:
    """One statement per main input, strongest first."""
    return [_reason(item, decision["category"]) for item in decision["main_model_inputs"]]
