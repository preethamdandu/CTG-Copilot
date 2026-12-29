"""MCP tools and their error paths."""

import asyncio

import pytest

from mcp_server.server import (
    compute_features,
    get_guideline,
    get_record,
    mcp,
    predict_risk,
    search_guidelines,
)


def _assert_error(result: dict, fragment: str) -> None:
    assert result["ok"] is False
    assert fragment in result["error"]
    assert "Traceback" not in result["error"]
    assert "disclaimer" in result


@pytest.mark.locked_records
def test_get_record_returns_metadata_and_downsampled_trace() -> None:
    result = get_record("1001")
    assert result["ok"] is True
    assert result["record_id"] == "1001"
    assert result["metadata"]["ph"] == 7.14
    assert result["trace_fs_hz"] == 1.0
    assert len(result["fhr"]) == result["n_samples"] // 4
    assert len(result["uc"]) == len(result["fhr"])
    assert "disclaimer" in result


@pytest.mark.integration
def test_compute_features_returns_window_features_without_a_reference_category() -> None:
    result = compute_features("1004")
    assert result["ok"] is True
    assert result["feature_window_minutes"] == 10
    assert result["reference_window_minutes"] == 60
    for key in (
        "baseline_bpm",
        "stv_ms",
        "variability_bpm",
        "n_accelerations",
        "n_late",
        "reduced_variability_minutes",
        "n_repetitive_late_or_prolonged",
        "tachycardia_minutes",
        "bradycardia_minutes",
        "baseline_bpm_60min",
        "variability_bpm_60min",
        "n_variable_60min",
        "repetitive_late_or_prolonged",
        "late_or_prolonged_span_minutes",
        "longest_decel_minutes",
        "n_contractions_60min",
        "deceleration_share",
    ):
        assert key in result
    assert "figo_category" not in result
    assert "figo_category_reference2" not in result


@pytest.mark.locked_records
def test_missing_uc_returns_null_contraction_fields() -> None:
    from ctg.config import load_config, repo_root
    from ctg.load import load_record
    from mcp_server.server import feature_payload

    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1001")
    payload = feature_payload(
        record.record_id, record.fhr, None, record.fs, metadata=record.metadata
    )
    assert payload["n_contractions_60min"] is None
    assert payload["deceleration_share"] is None
    assert payload["n_late"] is None
    assert payload["n_late_60min"] is None
    assert payload["repetitive_late_or_prolonged"] is None
    assert "UC channel is missing" in payload["uc_missing_reason"]
    assert "figo_category_reference2" not in payload


def test_inputs4_payload_on_a_pathological_reference_record() -> None:
    from ctg.config import load_config, repo_root
    from ctg.features import PROLONGED_SECONDS_INPUTS4, reference_category
    from ctg.load import load_record
    from ctg.window import stage_two_end_sample

    from mcp_server.server import feature_payload

    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1027")
    result = feature_payload(
        "1027", record.fhr, record.uc, record.fs, input_version="inputs-4", metadata=record.metadata
    )
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    expected = reference_category(
        record.fhr, record.uc, record.fs, end=end, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
    )
    assert result["figo_category"] == expected


def test_compute_features_includes_missing_figo_rule_inputs() -> None:
    from ctg.config import load_config, repo_root
    from ctg.features import reference_summary
    from ctg.load import load_record

    result = compute_features("1027")
    config = load_config()
    record = load_record(repo_root() / config["data"]["raw_dir"] / "1027")
    from ctg.features import PROLONGED_SECONDS_INPUTS4
    from ctg.window import stage_two_end_sample

    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    summary = reference_summary(
        record.fhr, record.uc, record.fs, end=end, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
    )
    assert result["baseline_bpm_60min"] == summary["baseline_bpm"]
    assert result["variability_bpm_60min"] == summary["variability_bpm"]
    assert result["n_variable_60min"] == summary["n_variable"]
    assert result["late_or_prolonged_span_minutes"] == summary["late_or_prolonged_span_minutes"]
    assert result["longest_decel_minutes"] == summary["longest_decel_minutes"]
    assert result["repetitive_late_or_prolonged"] is (
        int(summary["n_repetitive_late_or_prolonged"]) > 0
    )
    assert "rule" not in result
    assert "fired_rule" not in result


@pytest.mark.integration
def test_predict_risk_returns_probability_and_model_version() -> None:
    result = predict_risk("1004")
    assert result["ok"] is True
    assert 0.0 <= result["probability_acidosis"] <= 1.0
    assert result["model_version"] == "acidosis-logreg-inputs5-dev"
    assert "ph_threshold" not in result
    assert result["score_source"] == "out_of_fold"
    from agent.mcp_tools import sanitize_tool_result

    cleaned = sanitize_tool_result("predict_risk", result)
    assert "ph_threshold" not in cleaned
    assert "probability_acidosis" in cleaned
    assert cleaned["score_source"] == "out_of_fold"


def test_search_guidelines_returns_ids() -> None:
    result = search_guidelines("late decelerations", k=5)
    assert result["ok"] is True
    ids = [entry["id"] for entry in result["entries"]]
    assert "FIGO-2015-DEC-LATE" in ids


def test_get_guideline_returns_one_entry() -> None:
    result = get_guideline("FIGO-2015-CLASS-PATHOLOGICAL")
    assert result["ok"] is True
    assert result["entry"]["id"] == "FIGO-2015-CLASS-PATHOLOGICAL"
    assert result["entry"]["pattern"]


@pytest.mark.parametrize(
    "record_id, fragment",
    [
        ("9999", "unknown record id"),
        ("10", "4-digit"),
        ("../1001", "4-digit"),
        ("", "4-digit"),
        ("abcd", "4-digit"),
    ],
)
def test_record_tools_reject_bad_ids(record_id: str, fragment: str) -> None:
    for tool in (get_record, compute_features, predict_risk):
        _assert_error(tool(record_id), fragment)


def test_search_rejects_empty_query_and_bad_k() -> None:
    _assert_error(search_guidelines("   "), "non-empty")
    _assert_error(search_guidelines("late", k=0), "k must be")
    _assert_error(search_guidelines("late", k=11), "k must be")


def test_get_guideline_rejects_unknown_and_empty_ids() -> None:
    _assert_error(get_guideline("FIGO-DOES-NOT-EXIST"), "unknown guideline id")
    _assert_error(get_guideline("  "), "non-empty")


def test_server_lists_the_five_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = sorted(tool.name for tool in tools)
    assert names == [
        "compute_features",
        "get_guideline",
        "get_record",
        "predict_risk",
        "search_guidelines",
    ]
    for tool in tools:
        assert tool.description
