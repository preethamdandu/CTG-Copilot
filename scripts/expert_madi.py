"""Compare the site's baseline with the baseline of human experts, as MADI. Rules: docs/expert_check_rules.md.

    PYTHONPATH=. python scripts/expert_madi.py

MADI is the "Morphological Analysis Discordance Index" of Boudet and others (Comput Biol Med 2019;114:103468): 0% when two baselines
are the same, towards 100% when they are far apart for how much the heart rate moves around them. This is our own
program of its definition. The published methods must come out at their known values, and a test checks four of them.
Writes totals only, to docs/expert_check.json. Research only, not for clinical use.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from scripts.expert_check import FOLDER, FS, SITE, Expert, clean_rate, experts, method, methods, part, read_fhr, save, site_reading

MINUTE = 60 * FS
SHORT_SAMPLES = 5 * FS
STRAY_SAMPLES = 30 * FS
STRAY_BPM = 25.0
FLOOR_BPM = 3.0


def _pieces(rate: np.ndarray) -> list[int]:
    """First samples of the pieces of signal that follow missing signal."""
    return [int(k) + 1 for k in np.flatnonzero((rate[:-1] == 0) & (rate[1:] > 0))]


def _length(rate: np.ndarray, first: int) -> int | None:
    """Samples until the signal is missing again. None when it lasts to the end."""
    missing = np.flatnonzero(rate[first:] == 0)
    return int(missing[0]) if missing.size else None


def remove_small_parts(rate: np.ndarray) -> np.ndarray:
    """The cleaning before MADI: pieces under 5 seconds, and pieces under 30 seconds that lie 25 bpm off on both sides.

    Missing signal is 0. As in the original, the two samples after a removed piece go too.
    """
    rate = rate.copy()
    for first in _pieces(rate):
        length = _length(rate, first)
        if length is not None and length + 1 < SHORT_SAMPLES:
            rate[first : first + length + 2] = 0
    for first in _pieces(rate):
        length = _length(rate, first)
        if length is None or length + 1 >= STRAY_SAMPLES:
            continue
        before, after = np.flatnonzero(rate[:first]), np.flatnonzero(rate[first + length + 1 :])
        if before.size and after.size:
            steps = np.array([rate[first] - rate[before[-1]], rate[first + length - 1] - rate[first + length + 1 + after[0]]])
            if (steps < -STRAY_BPM).all() or (steps > STRAY_BPM).all():
                rate[first : first + length + 2] = 0
    return rate


def scored_rate(raw: np.ndarray, expert: Expert) -> np.ndarray:
    """The heart rate on which the baselines are compared, with 0 where nothing is compared."""
    rate = remove_small_parts(np.nan_to_num(clean_rate(raw, expert.unreliable)))
    for minutes in (*expert.not_to_analyse, np.array([rate.size / MINUTE - 1, rate.size / MINUTE])):
        rate[part(minutes, rate.size)] = 0
    return rate


def madi(rate: np.ndarray, one: np.ndarray, two: np.ndarray) -> float:
    """From 0 to 1. Samples without a heart rate are cut out first, so a minute is 240 valid samples."""
    valid = rate != 0
    rate, one, two = rate[valid], one[valid], two[valid]

    def spread(line: np.ndarray) -> np.ndarray:
        """Distance between heart rate and baseline in the minute around each sample."""
        total = np.r_[0.0, np.cumsum((line - rate) ** 2)]
        return np.sqrt(np.maximum(total[MINUTE:] - total[:-MINUTE], 0) / MINUTE) + FLOOR_BPM

    apart = (one - two)[MINUTE // 2 : -(MINUTE // 2)] ** 2
    return float(np.mean(apart / (spread(one)[1:] * spread(two)[1:] + apart)))


def method_madi(name: str) -> float:
    """In percent, the median over the recordings."""
    lines = method(name)
    return 100 * float(np.median([madi(scored_rate(read_fhr(FOLDER / "traindata" / e.name)[0], e), e.baseline, lines[e.name][0]) for e in experts()]))


def _one(expert: Expert) -> dict[str, float]:
    raw, uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate = scored_rate(raw, expert)
    line, _events = site_reading(clean_rate(raw, expert.unreliable), uc)
    found = {SITE: madi(rate, expert.baseline, line)}
    return found | {name: madi(rate, expert.baseline, method(name)[expert.name][0]) for name in methods()}


def measure() -> dict[str, Any]:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        rows = list(pool.map(_one, experts()))
    result = {}
    for who in rows[0]:
        low, middle, high = np.percentile([100 * row[who] for row in rows], [25, 50, 75])
        result[who] = {"madi": round(float(middle), 2), "middle_half": [round(float(low), 2), round(float(high), 2)]}
    return result


def main() -> None:
    result = measure()
    save("baseline", result)
    for who, r in sorted(result.items(), key=lambda row: row[1]["madi"]):
        print(f"{who:<12}{r['madi']:>6.2f}%   middle half of the recordings {r['middle_half'][0]:.2f} to {r['middle_half'][1]:.2f}%")


if __name__ == "__main__":
    main()
