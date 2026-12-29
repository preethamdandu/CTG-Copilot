"""Guards that should catch swapped labels, floor mix-ups, window drift, leaks, and duplicate rows."""

from __future__ import annotations

import asyncio
from pathlib import Path

import numpy as np
import pytest

from agent.mcp_tools import sanitize_tool_result
from ctg.annotations import CLASS_NAME
from ctg.config import load_config, repo_root
from ctg.features import compute_features
from ctg.load import load_record
from ctg.preprocess import extract_last_complete_window, fill_short_gaps, mark_missing
from evals.metrics import score_rows
from evals.run_evals import run_suite
from mcp_server.server import compute_features as compute_features_tool


def test_expert_label_codes_are_not_swapped() -> None:
    assert CLASS_NAME == {"1": "normal", "2": "suspicious", "3": "pathological"}


def test_model_only_score_does_not_use_the_after_floor_category() -> None:
    rows = [
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": "pathological",
            "model_category": "suspicious",
            "final_category": "pathological",
            "risk_level": "high",
            "citations": [],
            "recommended_actions": [],
        },
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": "normal",
            "model_category": "normal",
            "final_category": "normal",
            "risk_level": "low",
            "citations": [],
            "recommended_actions": [],
        },
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": "suspicious",
            "model_category": "suspicious",
            "final_category": "suspicious",
            "risk_level": "medium",
            "citations": [],
            "recommended_actions": [],
        },
    ]
    metrics = score_rows(rows)
    assert metrics["model_only_balanced_accuracy"] < metrics["after_floor_balanced_accuracy"]
    assert metrics["model_only_pathological_recall"] == 0.0
    assert metrics["after_floor_pathological_recall"] == 1.0


def test_feature_window_is_the_last_usable_window() -> None:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1004")
    filled = fill_short_gaps(mark_missing(record.fhr), fs=record.fs)
    window, end = extract_last_complete_window(filled, fs=record.fs, minutes=10.0)
    start = end - window.size
    features = compute_features(record.fhr, record.uc, record.fs)
    from ctg.features import baseline_fhr

    assert features.baseline_bpm == baseline_fhr(window)
    first = filled[: window.size]
    if np.isfinite(first).any() and baseline_fhr(first) != features.baseline_bpm:
        assert features.baseline_bpm != baseline_fhr(first)
    assert start >= 0


@pytest.mark.integration
def test_sanitized_features_do_not_include_the_reference_label() -> None:
    cleaned = sanitize_tool_result("compute_features", compute_features_tool("1004"))
    assert "figo_category" not in cleaned
    assert cleaned["ok"] is True


def test_duplicate_checkpoint_rows_are_rejected(tmp_path: Path) -> None:
    checkpoint = tmp_path / "dup.jsonl"
    checkpoint.write_text(
        '{"case_id": "record-1004", "schema_valid": true}\n'
        '{"case_id": "record-1004", "schema_valid": true}\n'
    )

    async def assess(case, prompt_version):  # noqa: ANN001
        raise AssertionError("duplicate checkpoint should fail before assessment")

    with pytest.raises(ValueError, match="duplicate checkpoint row"):
        asyncio.run(
            run_suite(
                [{"case_id": "record-1004", "kind": "record", "record_id": "1004", "reference_category": "suspicious"}],
                "v3",
                pause_s=0.0,
                checkpoint=checkpoint,
                assess_case=assess,
            )
        )
