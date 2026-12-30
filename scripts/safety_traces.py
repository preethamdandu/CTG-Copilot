"""Invented one-hour recordings with one long fall each, or with one lasting change of the baseline. No patient data.

For the safety rules in part 3 of docs/expert_check_rules.md. This file does not use the measuring code. Research only, not for clinical use.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from scripts.invented_traces import FS, SECONDS, _bump, _gaps

DEVELOP, FINAL = 20270201, 20270202  # seeds: while a version is made, and for its one final check
QUALITIES = ("clean", "noisy", "gaps", "hard")
SHAPES = {"3 to 5 minutes": (210, 300), "5 to 10 minutes": (310, 600), "over 10 minutes": (610, 1200), "not recovered": (210, 1200)}
OPEN = "not recovered"
APART = 60  # seconds without another event beside a long fall


@dataclass(frozen=True)
class LongTrace:
    fs: int
    fhr: np.ndarray  # 0 where the signal is missing
    uc: np.ndarray
    baseline: np.ndarray  # one value per second
    long: tuple[int, int] | None  # the long fall, in seconds
    shape: str
    others: list[tuple[int, int]]  # short falls


def _signal(rng: np.random.Generator, curve: np.ndarray, quality: str) -> np.ndarray:
    """Variability, noise and gaps on top of the curve, as in the other invented traces."""
    fine = np.arange(SECONDS * FS) / FS
    noisy = quality != "clean"
    waves = sum(np.sin(2 * np.pi * fine / period + rng.uniform(0, 7)) for period in rng.uniform(8, 30, 3))
    fhr = np.interp(fine, np.arange(SECONDS), curve) + rng.uniform(6, 18) / 6 * waves + rng.normal(0, 2.0 if noisy else 0.7, fine.size)
    if noisy:
        for start in rng.integers(0, fine.size - 12, 10):
            fhr[start : start + int(rng.integers(4, 12))] += rng.uniform(20, 60) * rng.choice([-1, 1])
    if quality in ("gaps", "hard"):
        fhr[np.repeat(_gaps(rng, rng.uniform(0.10, 0.30) if quality == "hard" else rng.uniform(0.05, 0.20)), FS)] = 0
    return np.maximum(fhr, 0)


def _short_falls(rng: np.random.Generator, change: np.ndarray, kept: tuple[float, float] | None) -> list[tuple[int, int]]:
    """Short falls of 20 to 50 bpm, away from the seconds ``kept`` for the long one."""
    t, falls, start = np.arange(SECONDS, dtype=float), [], float(rng.uniform(60, 400))
    while start < SECONDS - 180:
        down, hold, up = rng.uniform(8, 35), rng.uniform(5, 45), rng.uniform(10, 35)
        end = start + down + hold + up
        if rng.random() < 0.5 and (kept is None or end + APART < kept[0] or start - APART > kept[1]):
            change += _bump(t, start, down, hold, up) * -rng.uniform(20, 50)
            falls.append((round(start), round(end)))
        start = end + rng.uniform(90, 300)
    return falls


def invent_long(number: int, seeds: int) -> LongTrace:
    """Trace ``number``: every shape in every quality in turn. The floor of a long fall is not flat: it moves by up to 8 bpm."""
    rng = np.random.default_rng([seeds, 1, number])
    shape, quality = tuple(SHAPES)[number % len(SHAPES)], QUALITIES[number // len(SHAPES) % len(QUALITIES)]
    t = np.arange(SECONDS, dtype=float)
    drift = 15 if quality == "hard" else 5
    baseline = rng.uniform(118, 155) + rng.uniform(-drift, drift) * (t / SECONDS - 0.5)
    down, up, depth, length = rng.uniform(15, 60), rng.uniform(20, 90), rng.uniform(25, 60), rng.uniform(*SHAPES[shape])
    if shape == OPEN:
        start, end = SECONDS - length, float(SECONDS)
        size = _bump(t, start, down, 2 * SECONDS, up)
    else:
        start = rng.uniform(150, SECONDS - length - 150)
        end = start + length
        size = _bump(t, start, down, length - down - up, up)
    floor = rng.uniform(2, 8) * np.sin(2 * np.pi * t / rng.uniform(90, 400) + rng.uniform(0, 7))
    change = size * (floor - depth)
    others = _short_falls(rng, change, (start, end))
    uc = np.clip(10 + rng.normal(0, 0.5, SECONDS * FS), 0, 127)
    return LongTrace(FS, _signal(rng, baseline + change, quality), uc, baseline, (round(start), round(end)), shape, others)


def invent_change(number: int, seeds: int) -> LongTrace:
    """Trace ``number`` with a lasting change of the baseline by 10 to 25 bpm in 5 to 20 minutes, down or up in turn. No long fall."""
    rng = np.random.default_rng([seeds, 2, number])
    t = np.arange(SECONDS, dtype=float)
    size, length = rng.uniform(10, 25) * (-1 if number % 2 == 0 else 1), rng.uniform(300, 1200)
    begin = rng.uniform(600, SECONDS - 1200 - length)  # at least 20 minutes at the new level
    baseline = (rng.uniform(135, 155) if size < 0 else rng.uniform(115, 135)) + size * np.clip((t - begin) / length, 0, 1)
    change = np.zeros(SECONDS)
    others = _short_falls(rng, change, None)
    uc = np.clip(10 + rng.normal(0, 0.5, SECONDS * FS), 0, 127)
    return LongTrace(FS, _signal(rng, baseline + change, QUALITIES[number // 2 % len(QUALITIES)]), uc, baseline, None, "change down" if size < 0 else "change up", others)
