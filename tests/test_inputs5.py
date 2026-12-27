"""Inputs-5: local baseline, and 60-minute features when the last 10 minutes have no signal."""

from __future__ import annotations

import numpy as np
import pytest

from agent.mcp_tools import sanitize_tool_result
from ctg.config import load_config, repo_root
from ctg.features import compute_features
from ctg.load import load_record
from mcp_server.server import feature_payload

FS = 4.0
N = 60 * 60 * 4


def _payload(fhr: np.ndarray, version: str = "inputs-5") -> dict:
    metadata = {"pos_ii_stage_sample": N}
    return feature_payload("1004", fhr, np.zeros(fhr.size), FS, input_version=version, metadata=metadata)


def _noise(size: int = N) -> np.ndarray:
    return np.random.default_rng(0).normal(0, 2, size)


def test_baseline_is_not_the_floor_of_repeated_decelerations() -> None:
    """True baseline 150. Four 90 s dips to 90 fill 6 of the last 10 minutes."""
    fhr = 150 + _noise()
    for k in range(4):
        start = N - 2400 + int((20 + k * 145) * FS)
        fhr[start : start + 360] -= 60
    payload = _payload(fhr)
    assert payload["baseline_bpm"] == pytest.approx(150, abs=3)
    assert payload["n_accelerations"] == 0
    assert payload["n_early"] + payload["n_late"] + payload["n_variable"] + payload["n_prolonged"] == 4


def test_decelerations_are_found_on_both_sides_of_a_real_baseline_change() -> None:
    """115 bpm for 35 minutes, then 175 bpm for 25 minutes, with three 40 s dips after the step."""
    fhr = np.r_[np.full(8400, 115.0), np.full(6000, 175.0)] + _noise()
    for k in range(3):
        fhr[9600 + k * 1500 : 9760 + k * 1500] -= 40
    payload = _payload(fhr)
    assert payload["baseline_bpm"] == pytest.approx(175, abs=3)
    assert payload["n_variable_60min"] == 3


def _dev(record_id: str, version: str) -> dict:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    return feature_payload(
        record_id, record.fhr, record.uc, record.fs, input_version=version, metadata=record.metadata
    )


@pytest.mark.parametrize("record_id", ["1004", "1396", "1488", "1007", "1118", "1181"])
def test_records_without_a_confirmed_bug_equal_inputs4(record_id: str) -> None:
    """No conflict in the first three. In the last three a sustained level cannot be confirmed."""
    old, new = (
        sanitize_tool_result("compute_features", {"ok": True, **_dev(record_id, version)})
        for version in ("inputs-4", "inputs-5")
    )
    assert new == old


def test_sustained_drop_is_a_new_baseline_not_a_deceleration() -> None:
    """160 bpm, then 130 bpm for the last 24 minutes with one spike that splits the run."""
    fhr = np.full(N, 160.0) + _noise()
    fhr[-24 * 240 :] -= 30
    fhr[-15 * 240 : -15 * 240 + 40] += 40
    old, new = _payload(fhr, "inputs-4"), _payload(fhr)
    assert old["n_prolonged_60min"] >= 1
    assert new["n_prolonged_60min"] == 0
    assert new["baseline_bpm"] == old["baseline_bpm"] == pytest.approx(130, abs=1)


def test_record_1364_baseline_drop_is_not_a_prolonged_deceleration() -> None:
    assert _dev("1364", "inputs-4")["n_prolonged_60min"] == 2
    assert _dev("1364", "inputs-5")["n_prolonged_60min"] == 0


def test_lost_last_ten_minutes_keep_the_sixty_minute_features() -> None:
    fhr = 140 + _noise()
    fhr[-3000:] = 0.0
    payload = _payload(fhr)
    assert payload["baseline_bpm"] is None
    assert payload["n_accelerations"] is None
    assert payload["invalid_fraction"] == 1.0
    assert payload["baseline_bpm_60min"] == pytest.approx(140, abs=1)
    cleaned = sanitize_tool_result("compute_features", {"ok": True, **payload})
    assert "last 10 minutes" in cleaned["short_window_missing_reason"]


@pytest.mark.parametrize("record_id", ["1218", "1305", "1309"])
def test_dev_records_without_recent_signal_return_sixty_minute_features(record_id: str) -> None:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    payload = feature_payload(
        record_id, record.fhr, record.uc, record.fs, input_version="inputs-5", metadata=record.metadata
    )
    assert payload["baseline_bpm"] is None
    assert np.isfinite(payload["baseline_bpm_60min"])


def test_no_signal_in_the_whole_window_is_still_an_error() -> None:
    with pytest.raises(ValueError, match="no finite FHR"):
        _payload(np.zeros(N))


def test_inputs5_ignores_signal_after_the_window() -> None:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1004")
    end = int(record.metadata["pos_ii_stage_sample"])
    fhr, uc = np.array(record.fhr, dtype=float), np.array(record.uc, dtype=float)
    args = {"input_version": "inputs-5", "metadata": record.metadata}
    before = feature_payload("1004", fhr, uc, record.fs, **args)
    fhr[end:], uc[end:] = 60.0, 90.0
    assert feature_payload("1004", fhr, uc, record.fs, **args) == before


def test_inputs4_still_has_its_original_behaviour() -> None:
    with pytest.raises(ValueError, match="no finite FHR samples for baseline"):
        fhr = 140 + _noise()
        fhr[-3000:] = 0.0
        compute_features(fhr, None, FS, end=N, fixed_end=True)


def test_gap_at_the_window_end_is_not_filled_from_later_signal() -> None:
    """A short gap that crosses the window end has no in-window anchor on its right."""
    fhr = np.r_[140 + _noise(), np.full(400, 200.0)]
    fhr[N - 40 : N + 4] = 0.0
    metadata = {"pos_ii_stage_sample": N}
    args = {"input_version": "inputs-5", "metadata": metadata}
    before = feature_payload("1004", fhr, np.zeros(fhr.size), FS, **args)
    fhr[N + 4 :] = 60.0
    assert feature_payload("1004", fhr, np.zeros(fhr.size), FS, **args) == before
    assert before["invalid_fraction"] == pytest.approx(40 / 2400)
