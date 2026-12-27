"""Decide in code whether the whole analysis window has enough signal to assess.

The limit is ``preprocess.min_valid_fraction``: more than half of the heart-rate
samples must be valid. It is applied to the 60 minutes ending at Pos. II.st., after
the same short-gap filling as inputs-5. Minutes that were never recorded count as
missing. No label, score, or model output is used.

Research and education only — not medical advice.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.preprocess import fill_short_gaps
from ctg.window import INPUTS4_MINUTES, slice_ending_at, stage_two_end_sample


@dataclass(frozen=True)
class SignalCheck:
    """``valid_fraction`` is over the full 60 minutes."""

    can_assess: bool
    valid_minutes: float
    valid_fraction: float


def signal_check(fhr: np.ndarray, fs: float, end: int) -> SignalCheck:
    """Check the 60 minutes ending at sample ``end``."""
    filled = fill_short_gaps(np.asarray(fhr, dtype=float)[:end], fs=fs)
    segment, _start, _end = slice_ending_at(filled, end, fs, INPUTS4_MINUTES)
    minutes = float(np.isfinite(segment).sum() / fs / 60.0)
    fraction = minutes / INPUTS4_MINUTES
    limit = float(load_config()["preprocess"]["min_valid_fraction"])
    return SignalCheck(can_assess=fraction > limit, valid_minutes=minutes, valid_fraction=fraction)


def signal_check_for_record(record_id: str) -> SignalCheck:
    """Check one record by its CTU-UHB id."""
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    return signal_check(record.fhr, record.fs, stage_two_end_sample(record.metadata, int(record.fhr.size)))
