"""Inputs-4 payloads must ignore signal after Pos. II.st."""

from __future__ import annotations

import numpy as np

from agent.mcp_tools import sanitize_tool_result
from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from mcp_server.server import compute_features, get_record, predict_risk


def _payloads(record_id: str) -> dict[str, dict]:
    return {
        "get_record": sanitize_tool_result("get_record", get_record(record_id)),
        "compute_features": sanitize_tool_result("compute_features", compute_features(record_id)),
        "predict_risk": sanitize_tool_result("predict_risk", predict_risk(record_id)),
    }


def test_signal_after_pos_ii_st_does_not_change_the_model_payload(monkeypatch) -> None:
    from mcp_server import server

    record_id = "1004"
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    assert end < record.fhr.size
    before = _payloads(record_id)

    mutated_fhr = np.array(record.fhr, dtype=float, copy=True)
    mutated_uc = np.array(record.uc, dtype=float, copy=True)
    mutated_fhr[end:] = 60.0
    mutated_uc[end:] = 90.0

    def fake_load(path):  # noqa: ANN001
        loaded = load_record(path)
        if loaded.record_id != record_id:
            return loaded
        return type(loaded)(
            record_id=loaded.record_id,
            fs=loaded.fs,
            fhr=mutated_fhr,
            uc=mutated_uc,
            metadata=loaded.metadata,
        )

    monkeypatch.setattr(server, "load_record", fake_load)
    after = _payloads(record_id)
    assert before == after
    window_samples = min(end, int(round(60 * 60 * record.fs)))
    assert before["get_record"]["n_samples"] == window_samples
    assert before["get_record"]["fhr_summary"]["n_points"] == window_samples // 4
    assert "pos_ii_stage_sample" not in before["get_record"]["metadata"]
