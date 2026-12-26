"""Inputs-4 analysis window: 60 minutes ending at Pos. II.st.

Research and education only — not medical advice.
"""

from __future__ import annotations

import numpy as np

INPUTS4_MINUTES = 60.0
INPUTS4_SHORT_MINUTES = 10.0
INPUTS4_PROLONGED_SECONDS = 180.0


def stage_two_end_sample(metadata: dict[str, object], n_samples: int) -> int:
    """Return Pos. II.st. as a sample index. ``-1`` means the position is missing."""
    pos = metadata.get("pos_ii_stage_sample")
    if not isinstance(pos, (int, np.integer)):
        raise ValueError("Pos. II.st. is missing")
    end = int(pos)
    if end < 0:
        raise ValueError("Pos. II.st. is missing")
    if end > n_samples:
        raise ValueError("Pos. II.st. is past the end of the recording")
    if end == 0:
        raise ValueError("Pos. II.st. leaves no first-stage signal")
    return end


def slice_ending_at(
    signal: np.ndarray,
    end: int,
    fs: float,
    minutes: float,
) -> tuple[np.ndarray, int, int]:
    """Return the samples in ``minutes`` ending at ``end``, plus the start index."""
    values = np.asarray(signal)
    if end < 0 or end > values.size:
        raise ValueError("window end is outside the signal")
    width = int(round(minutes * 60.0 * fs))
    start = max(0, end - width)
    return values[start:end], start, end
