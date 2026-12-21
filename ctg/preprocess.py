"""FHR gap handling and the last 10-minute window before delivery.

Uterine-contraction samples are not passed through :func:`mark_missing`.
A tocodynamometer reading of 0 is a resting value, not a dropout. CTU-UHB
marks missing fetal heart rate as 0 bpm.
"""

from __future__ import annotations

import numpy as np

WINDOW_MINUTES = 10.0
MAX_GAP_SECONDS = 15.0
MIN_VALID_FRACTION = 0.5
SAMPLES_10_MIN_AT_4HZ = 2400


def mark_missing(signal: np.ndarray) -> np.ndarray:
    """Return a float copy of an FHR signal where 0 and non-finite samples are NaN.

    A fetal heart rate of 0 bpm in this dataset is a dropout, not a measurement.
    """
    values = np.asarray(signal, dtype=float).copy()
    values[(values == 0.0) | ~np.isfinite(values)] = np.nan
    return values


def fill_short_gaps(
    signal: np.ndarray,
    fs: float,
    max_gap_seconds: float = MAX_GAP_SECONDS,
) -> np.ndarray:
    """Linearly interpolate FHR gaps shorter than ``max_gap_seconds``.

    Zeros are treated as missing first. A gap is a run of missing samples.
    Its duration is ``n_samples / fs``. Runs shorter than ``max_gap_seconds``
    with a finite sample on both sides are filled with ``numpy.interp``.
    Longer runs stay NaN. A run that touches either end of the signal stays
    NaN, because it has no anchor on one side.

    Parameters
    ----------
    signal:
        FHR samples in bpm.
    fs:
        Sampling frequency in Hz.
    max_gap_seconds:
        Gaps of this duration or longer are left invalid.
    """
    if fs <= 0:
        raise ValueError(f"fs must be positive, got {fs}")
    values = mark_missing(signal)
    missing = np.isnan(values)
    index = 0
    n_samples = values.size
    while index < n_samples:
        if not missing[index]:
            index += 1
            continue
        end = index + 1
        while end < n_samples and missing[end]:
            end += 1
        duration = (end - index) / fs
        has_left = index > 0
        has_right = end < n_samples
        if duration < max_gap_seconds and has_left and has_right:
            values[index:end] = np.interp(
                np.arange(index, end),
                [index - 1, end],
                [values[index - 1], values[end]],
            )
        index = end
    return values


def window_length(fs: float, minutes: float = WINDOW_MINUTES) -> int:
    """Number of samples in a window of ``minutes`` at ``fs`` Hz."""
    if fs <= 0 or minutes <= 0:
        raise ValueError(f"fs and minutes must be positive, got fs={fs}, minutes={minutes}")
    return int(round(minutes * 60.0 * fs))


def extract_last_window(
    signal: np.ndarray,
    fs: float,
    minutes: float = WINDOW_MINUTES,
) -> np.ndarray:
    """Return the last ``minutes`` of ``signal``, ending at the final sample.

    The recording ends at delivery in CTU-UHB (``Sig2Birth`` is an offset
    after the file, not extra samples inside it), so the last sample is the
    sample closest to birth. The returned array has length
    :func:`window_length` (2,400 samples at 4 Hz for 10 minutes).

    Raises
    ------
    ValueError
        If the signal is shorter than the requested window.
    """
    values = np.asarray(signal, dtype=float)
    needed = window_length(fs, minutes)
    if values.size < needed:
        raise ValueError(
            f"signal has {values.size} samples; need {needed} "
            f"for a {minutes:g}-minute window at {fs:g} Hz"
        )
    return values[-needed:].copy()


def extract_last_complete_window(
    signal: np.ndarray,
    fs: float,
    minutes: float = WINDOW_MINUTES,
    min_valid_fraction: float = MIN_VALID_FRACTION,
) -> tuple[np.ndarray, int]:
    """Return the latest usable window, ending at or before the last finite sample.

    Some CTU-UHB files end with a long run of missing FHR. The search
    therefore ends at the last finite sample, not at the last sample of the
    file. From there it walks backward and returns the latest window of
    ``minutes`` in which more than ``min_valid_fraction`` of samples are
    finite. The default 0.5 matches the dataset's own quality floor (signal
    available for more than half of the recording).

    Returns
    -------
    window, end
        The window and the exclusive end index in ``signal``. Callers that
        slice the UC channel must use the same ``end``.

    Raises
    ------
    ValueError
        If the signal is shorter than the window, or no window meets the
        valid-sample fraction.
    """
    values = np.asarray(signal, dtype=float)
    needed = window_length(fs, minutes)
    if values.size < needed:
        raise ValueError(
            f"signal has {values.size} samples; need {needed} "
            f"for a {minutes:g}-minute window at {fs:g} Hz"
        )
    if not 0.0 < min_valid_fraction <= 1.0:
        raise ValueError(f"min_valid_fraction must be in (0, 1], got {min_valid_fraction}")
    finite = np.flatnonzero(np.isfinite(values))
    if finite.size == 0:
        raise ValueError("signal has no finite FHR samples")
    # Do not let a trailing dropout pull the window past the last real sample.
    search_end = int(finite[-1]) + 1
    if search_end < needed:
        raise ValueError(
            f"last finite sample is at index {int(finite[-1])}; need {needed} "
            f"samples before it for a {minutes:g}-minute window"
        )
    valid = np.isfinite(values[:search_end]).astype(np.int64)
    cumulative = np.concatenate([[0], np.cumsum(valid)])
    counts = cumulative[needed:] - cumulative[:-needed]
    eligible = np.flatnonzero(counts / needed > min_valid_fraction)
    if eligible.size == 0:
        raise ValueError(
            f"no {minutes:g}-minute window has more than "
            f"{min_valid_fraction:.0%} finite FHR samples"
        )
    start = int(eligible[-1])
    end = start + needed
    return values[start:end].copy(), end


def preprocess_fhr(
    fhr: np.ndarray,
    fs: float,
    minutes: float = WINDOW_MINUTES,
    max_gap_seconds: float = MAX_GAP_SECONDS,
    min_valid_fraction: float = MIN_VALID_FRACTION,
) -> np.ndarray:
    """Mark FHR dropouts, interpolate short gaps, and cut the last complete window.

    Interpolation uses the full recording, so a short gap on the window
    border can use an anchor just outside the window.
    """
    filled = fill_short_gaps(fhr, fs=fs, max_gap_seconds=max_gap_seconds)
    window, _end = extract_last_complete_window(
        filled,
        fs=fs,
        minutes=minutes,
        min_valid_fraction=min_valid_fraction,
    )
    return window
