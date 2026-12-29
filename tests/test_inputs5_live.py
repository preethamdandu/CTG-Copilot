"""The live agent, the safety floor, and the risk score all use inputs-5."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.mcp_tools import sanitize_tool_result
from agent.run import reference_for_record
from ctg.config import load_config, repo_root
from ctg.inputs5 import inputs5_summaries
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from evals.run_evals import INPUT_VERSION
from mcp_server.server import compute_features, current_input_version, feature_payload


def _saved(key: str) -> Path:
    return repo_root() / load_config()["risk_model"][key]


def _record(record_id: str):  # noqa: ANN202
    return load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)


def test_the_configured_version_is_inputs5_everywhere() -> None:
    assert current_input_version() == INPUT_VERSION == "inputs-5"


@pytest.mark.parametrize("record_id", ["1004", "1036", "1198", "1218", "1364"])
def test_the_live_tool_returns_the_inputs5_payload(record_id: str) -> None:
    record = _record(record_id)
    expected = feature_payload(
        record_id, record.fhr, record.uc, record.fs, input_version="inputs-5", metadata=record.metadata
    )
    live = compute_features(record_id)
    assert live["ok"] is True
    assert {key: live[key] for key in expected} == expected


@pytest.mark.parametrize("record_id", ["1004", "1036", "1198", "1218", "1364"])
def test_the_floor_uses_the_inputs5_reference(record_id: str) -> None:
    record = _record(record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    summary2 = inputs5_summaries(record.fhr, record.uc, record.fs, end)[2]
    assert reference_for_record(record_id) == summary2["figo_category_reference2"]


def test_the_old_floor_stays_reproducible() -> None:
    assert reference_for_record("1364", input_version="inputs-4") == "pathological"


@pytest.mark.integration
def test_dev_record_gets_its_out_of_fold_score() -> None:
    from mcp_server.server import predict_risk

    metrics = json.loads(_saved("inputs5_results_json").read_text())
    expected = {row["record_id"]: row["oof_probability"] for row in metrics["oof"]}
    result = predict_risk("1004")
    assert result["score_source"] == "out_of_fold"
    assert result["probability_acidosis"] == expected["1004"]
    assert result["model_version"] == "acidosis-logreg-inputs5-dev"


@pytest.mark.integration
def test_missing_recent_signal_gives_a_missing_score_not_an_error() -> None:
    from mcp_server.server import predict_risk

    cleaned = sanitize_tool_result("predict_risk", predict_risk("1218"))
    assert cleaned["ok"] is True
    assert cleaned["probability_acidosis"] is None
    assert cleaned["score_source"] == "missing"
    assert "last 10 minutes" in cleaned["probability_missing_reason"]


def test_the_smoke_set_has_no_locked_record() -> None:
    from agent.run import SMOKE_RECORDS
    from evals.run_evals import locked_test_ids

    assert not set(SMOKE_RECORDS) & locked_test_ids()
