"""Inputs-4 window, 3-minute prolonged rule, and earlier input versions."""

from __future__ import annotations

import numpy as np

from ctg.features import (
    PROLONGED_SECONDS,
    PROLONGED_SECONDS_INPUTS4,
    deceleration_counts,
)
from ctg.window import INPUTS4_PROLONGED_SECONDS
from mcp_server.server import feature_payload
from ctg.config import load_config, repo_root
from ctg.load import load_record


def test_inputs4_counts_prolonged_only_after_three_minutes() -> None:
    fs = 4.0
    n = int(10 * 60 * fs)
    fhr = np.full(n, 140.0)
    # 150 s is prolonged under the old 2-minute rule and not under 3 minutes.
    fhr[100:100 + int(150 * fs)] = 110.0
    old = deceleration_counts(fhr, np.zeros(n), fs, 140.0, prolonged_seconds=PROLONGED_SECONDS)
    new = deceleration_counts(
        fhr, np.zeros(n), fs, 140.0, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
    )
    assert old["prolonged"] == 1
    assert new["prolonged"] == 0
    assert INPUTS4_PROLONGED_SECONDS == 180.0
    fhr2 = np.full(n, 140.0)
    fhr2[100:100 + int(181 * fs)] = 110.0
    later = deceleration_counts(
        fhr2, np.zeros(n), fs, 140.0, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
    )
    assert later["prolonged"] == 1


def test_inputs3_payload_stays_on_the_end_of_recording_window() -> None:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1004")
    old = feature_payload(
        record.record_id,
        record.fhr,
        record.uc,
        record.fs,
        input_version="inputs-3",
        metadata=record.metadata,
    )
    new = feature_payload(
        record.record_id,
        record.fhr,
        record.uc,
        record.fs,
        input_version="inputs-4",
        metadata=record.metadata,
    )
    assert "n_contractions_60min" in old
    assert "n_contractions_60min" in new
    # The two windows are allowed to differ. The old path must still run.
    assert old["feature_window_minutes"] == 10
    assert new["feature_window_minutes"] == 10


def test_inputs4_short_window_ends_at_pos_ii_st() -> None:
    from ctg.features import baseline_fhr, compute_features
    from ctg.preprocess import fill_short_gaps
    from ctg.window import stage_two_end_sample

    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / "1004")
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    filled = fill_short_gaps(record.fhr, fs=record.fs)
    width = int(round(10 * 60 * record.fs))
    expected = baseline_fhr(filled[end - width : end])
    features = compute_features(
        record.fhr,
        record.uc,
        record.fs,
        end=end,
        fixed_end=True,
        prolonged_seconds=PROLONGED_SECONDS_INPUTS4,
    )
    assert features.baseline_bpm == expected
    first = baseline_fhr(filled[:width])
    assert features.baseline_bpm != first
