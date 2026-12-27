"""FastMCP server for CTG Copilot.

Research and education only — not medical advice.

Tools return a dictionary. Failures set ``ok`` to false and put a short
message in ``error``. They do not raise, so a client never receives a
stack trace.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from mcp.server.fastmcp import FastMCP

from ctg import DISCLAIMER
from ctg.config import load_config, repo_root
from ctg.features import PROLONGED_SECONDS_INPUTS4
from ctg.features import compute_features as features_for_record
from ctg.features import compute_model_features, reference2_summary, reference_summary
from ctg.inputs5 import inputs5_summaries, short_window_fields
from ctg.load import load_record
from ctg.window import INPUTS4_MINUTES, INPUTS4_SHORT_MINUTES, slice_ending_at, stage_two_end_sample
from ctg.risk_model import load_model, missing_features, predict_probability
from kb.retrieve import load_guidelines
from kb.retrieve import search as search_guideline_entries

mcp = FastMCP(
    "ctg-copilot",
    instructions=(
        "Research and education only — not medical advice. "
        "Tools read the public CTU-UHB dataset and return research outputs."
    ),
)

_RECORD_ID = re.compile(r"^\d{4}$")
_DOWNSAMPLE = 4
RISK_MISSING_REASON = (
    "The features of the last 10 minutes are incomplete, so there is no research risk score."
)
_MAX_K = 10
# These versions use the 60 minutes ending at Pos. II.st.
_FIXED_WINDOW_VERSIONS = frozenset({"inputs-4", "inputs-5"})


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    body = {"ok": True, "disclaimer": DISCLAIMER}
    body.update(payload)
    return body


def _error(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message, "disclaimer": DISCLAIMER}


def _raw_dir() -> Path:
    config = load_config()
    path = Path(config["data"]["raw_dir"])
    return path if path.is_absolute() else repo_root() / path


# Config key prefix of each version's own risk model. Inputs-1 to inputs-3 share the first one.
_RISK_PREFIX = {"inputs-4": "inputs4_", "inputs-5": "inputs5_"}


def _risk_setting(name: str) -> str:
    return str(load_config()["risk_model"][_RISK_PREFIX.get(current_input_version(), "") + name])


def _model_path() -> Path:
    path = Path(_risk_setting("model_path"))
    return path if path.is_absolute() else repo_root() / path


def _oof_scores() -> dict[str, float]:
    """Load out-of-fold scores for records the saved model was trained on."""
    path = Path(_risk_setting("results_json"))
    results_path = path if path.is_absolute() else repo_root() / path
    payload = json.loads(results_path.read_text())
    scores = {}
    for row in payload.get("oof") or []:
        scores[str(row["record_id"])] = float(row["oof_probability"])
    return scores


def probability_for_record(
    record_id: str,
    model: dict[str, Any],
    features: Any,
) -> tuple[float, str]:
    """Score a training record out of fold. Other records use the saved model."""
    oof = _oof_scores()
    if record_id in oof:
        return oof[record_id], "out_of_fold"
    return predict_probability(model, features), "full_fit"


def current_input_version() -> str:
    """Return the configured input version. Older versions stay reproducible."""
    version = str(load_config().get("eval", {}).get("input_version") or "inputs-4")
    if version not in {"inputs-1", "inputs-2", "inputs-3", "inputs-4", "inputs-5"}:
        raise ValueError(f"unknown input version: {version}")
    return version


def _require_record(record_id: str) -> Path:
    if not isinstance(record_id, str) or not _RECORD_ID.fullmatch(record_id.strip()):
        raise ValueError("record_id must be a 4-digit CTU-UHB id, for example 1001")
    record_id = record_id.strip()
    base = _raw_dir() / record_id
    if not base.with_suffix(".hea").is_file() or not base.with_suffix(".dat").is_file():
        raise ValueError(f"unknown record id: {record_id}")
    return base


def _json_safe(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _downsample(signal: np.ndarray, factor: int = _DOWNSAMPLE) -> list[float | None]:
    sampled = np.asarray(signal, dtype=float)[::factor]
    return [None if not np.isfinite(value) else float(value) for value in sampled]


def _call(action):
    try:
        return action()
    except ValueError as exc:
        return _error(str(exc))
    except Exception:
        return _error("The request could not be completed.")


@mcp.tool()
def get_record(record_id: str) -> dict[str, Any]:
    """Return header metadata and a downsampled FHR and UC trace.

    The trace keeps every 4th sample, so 4 Hz becomes 1 Hz. Missing FHR
    samples are null. ``record_id`` is the case id for this assessment.
    """

    def run() -> dict[str, Any]:
        record = load_record(_require_record(record_id))
        fhr = record.fhr
        uc = record.uc
        metadata = dict(record.metadata)
        if current_input_version() in _FIXED_WINDOW_VERSIONS:
            end = stage_two_end_sample(record.metadata, int(record.fhr.size))
            fhr, _start, _end = slice_ending_at(record.fhr, end, record.fs, INPUTS4_MINUTES)
            uc, _start, _end = slice_ending_at(record.uc, end, record.fs, INPUTS4_MINUTES)
            metadata["n_samples"] = int(fhr.size)
        return _ok(
            {
                "record_id": record.record_id,
                "fs_hz": record.fs,
                "trace_fs_hz": record.fs / _DOWNSAMPLE,
                "n_samples": int(fhr.size),
                "metadata": _json_safe(metadata),
                "fhr": _downsample(fhr),
                "uc": _downsample(uc),
            }
        )

    return _call(run)


def feature_payload(
    record_id: str,
    fhr: np.ndarray,
    uc: np.ndarray | None,
    fs: float,
    *,
    input_version: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the compute_features payload. ``uc=None`` means the UC channel is missing."""
    version = input_version or current_input_version()
    if version == "inputs-5":
        if metadata is None:
            raise ValueError("inputs-5 needs header metadata for Pos. II.st.")
        end = stage_two_end_sample(metadata, int(np.asarray(fhr).size))
        short, summary, summary2 = inputs5_summaries(fhr, uc, fs, end)
        return _payload_from_summaries(record_id, short, summary, summary2, uc_missing=uc is None)
    end = None
    prolonged = 120.0
    fixed_end = False
    short_minutes = 10.0
    if version == "inputs-4":
        if metadata is None:
            raise ValueError("inputs-4 needs header metadata for Pos. II.st.")
        end = stage_two_end_sample(metadata, int(np.asarray(fhr).size))
        prolonged = PROLONGED_SECONDS_INPUTS4
        fixed_end = True
        short_minutes = INPUTS4_SHORT_MINUTES
    features = features_for_record(
        fhr,
        uc,
        fs,
        minutes=short_minutes,
        end=end,
        prolonged_seconds=prolonged,
        fixed_end=fixed_end,
    )
    summary = reference_summary(
        fhr, uc, fs, end=end, prolonged_seconds=prolonged
    )
    summary2 = reference2_summary(
        fhr, uc, fs, end=end, prolonged_seconds=prolonged
    )
    return _payload_from_summaries(
        record_id, features.as_dict(), summary, summary2, uc_missing=uc is None
    )


def _payload_from_summaries(
    record_id: str,
    short: dict[str, Any],
    summary: dict[str, Any],
    summary2: dict[str, Any],
    *,
    uc_missing: bool,
) -> dict[str, Any]:
    """Join the 10-minute fields and the 60-minute summaries into one payload."""
    payload = dict(short)
    payload["record_id"] = record_id
    payload["feature_window_minutes"] = 10
    payload["reference_window_minutes"] = 60
    payload["reference_scheme"] = "FIGO 2015"
    payload["baseline_bpm_60min"] = summary["baseline_bpm"]
    payload["variability_bpm_60min"] = summary["variability_bpm"]
    payload["reduced_variability_minutes"] = summary["reduced_variability_minutes"]
    payload["increased_variability_minutes"] = summary["increased_variability_minutes"]
    payload["n_variable_60min"] = summary["n_variable"]
    payload["n_prolonged_60min"] = summary["n_prolonged"]
    payload["late_or_prolonged_span_minutes"] = summary["late_or_prolonged_span_minutes"]
    payload["longest_decel_minutes"] = summary["longest_decel_minutes"]
    payload["tachycardia_minutes"] = summary["tachycardia_minutes"]
    payload["bradycardia_minutes"] = summary["bradycardia_minutes"]
    payload["usable_uc_minutes"] = summary2["usable_uc_minutes"]
    payload["n_contractions_60min"] = summary2["n_contractions_60min"]
    payload["deceleration_share"] = summary2["deceleration_share"]
    if uc_missing:
        payload["n_early"] = None
        payload["n_late"] = None
        payload["n_late_60min"] = None
        payload["n_repetitive_late_or_prolonged"] = None
        payload["repetitive_late_or_prolonged"] = None
        payload["n_contractions_60min"] = None
        payload["deceleration_share"] = None
        payload["uc_missing_reason"] = "UC channel is missing, so contraction-based fields are null."
    else:
        payload["n_late_60min"] = summary["n_late"]
        payload["n_repetitive_late_or_prolonged"] = summary["n_repetitive_late_or_prolonged"]
        payload["repetitive_late_or_prolonged"] = int(summary["n_repetitive_late_or_prolonged"]) > 0
    return payload


@mcp.tool()
def compute_features(record_id: str) -> dict[str, Any]:
    """Return 10-minute features and 60-minute duration summaries.

    Features are baseline, STV, variability, accelerations, and the
    deceleration counts on the last usable 10-minute window. The 60-minute
    fields cover baseline, variability, variable-deceleration count,
    reduced-variability minutes, repetitive late or prolonged decelerations,
    the span of those decelerations, the longest deceleration, and minutes
    of tachycardia or bradycardia.
    """

    def run() -> dict[str, Any]:
        record = load_record(_require_record(record_id))
        return _ok(
            _json_safe(
                feature_payload(
                    record.record_id,
                    record.fhr,
                    record.uc,
                    record.fs,
                    metadata=record.metadata,
                )
            )
        )

    return _call(run)


@mcp.tool()
def predict_risk(record_id: str) -> dict[str, Any]:
    """Return the research acidosis probability and the saved model version.

    This is not a clinical risk score. The probability is null, with a
    reason, when the last 10 minutes have no usable features.
    """

    def run() -> dict[str, Any]:
        record = load_record(_require_record(record_id))
        model_path = _model_path()
        if not model_path.is_file():
            raise ValueError("risk model file is missing; train it with python -m ctg.risk_model")
        model = load_model(model_path)
        result = {
            "record_id": record.record_id,
            "model_version": _risk_setting("version"),
            "estimator": str(model["estimator"]),
        }
        if current_input_version() == "inputs-5":
            end = stage_two_end_sample(record.metadata, int(record.fhr.size))
            features = short_window_fields(record.fhr, record.uc, record.fs, end)
            if missing_features(features):
                return _ok(
                    {
                        **result,
                        "probability_acidosis": None,
                        "score_source": "missing",
                        "probability_missing_reason": RISK_MISSING_REASON,
                    }
                )
        else:
            end = None
            prolonged = 120.0
            if current_input_version() == "inputs-4":
                end = stage_two_end_sample(record.metadata, int(record.fhr.size))
                prolonged = PROLONGED_SECONDS_INPUTS4
            features = compute_model_features(
                record.fhr, record.uc, record.fs, end=end, prolonged_seconds=prolonged
            )
        probability, score_source = probability_for_record(record.record_id, model, features)
        return _ok({**result, "probability_acidosis": probability, "score_source": score_source})

    return _call(run)


@mcp.tool()
def search_guidelines(query: str, k: int = 5) -> dict[str, Any]:
    """Search the guideline summaries with BM25 and return up to ``k`` entries.

    ``query`` must be non-empty. ``k`` must be an integer from 1 to 10.
    Each hit includes the entry id.
    """

    def run() -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if not isinstance(k, int) or isinstance(k, bool) or k < 1 or k > _MAX_K:
            raise ValueError(f"k must be an integer from 1 to {_MAX_K}")
        hits = search_guideline_entries(query.strip(), k=k)
        return _ok({"query": query.strip(), "k": k, "entries": hits})

    return _call(run)


@mcp.tool()
def get_guideline(id: str) -> dict[str, Any]:
    """Return one guideline entry by its id.

    Unknown ids return an error. The id is the ``id`` field in the
    knowledge base, for example FIGO-2015-DEC-LATE.
    """

    def run() -> dict[str, Any]:
        if not isinstance(id, str) or not id.strip():
            raise ValueError("id must be a non-empty guideline id")
        wanted = id.strip()
        for entry in load_guidelines():
            if entry["id"] == wanted:
                return _ok({"entry": entry})
        raise ValueError(f"unknown guideline id: {wanted}")

    return _call(run)


def main() -> None:
    """Run the server on stdio for the MCP Inspector or another client."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
