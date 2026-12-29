"""Invented one-hour recordings with known events. The rules are in docs/accuracy_rules.md, second test.

This file does not use the measuring code, so that the test is not circular. No patient data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SETS = ("clean", "noisy", "gaps", "hard", "low")
SEEDS = 20261229  # of the second test, not used before it
FS = 4
SECONDS = 3600
EVENT_SECONDS = 15
APART_SECONDS = 30


@dataclass(frozen=True)
class Trace:
    fs: int
    fhr: np.ndarray  # 0 where the signal is missing, as in the public recordings
    uc: np.ndarray
    baseline: np.ndarray  # one value per second
    curve: np.ndarray  # the trace without variability, noise and gaps, one value per second
    falls: list[tuple[int, int, str]]
    accelerations: list[tuple[int, int]]
    contractions: list[tuple[int, int]]
    low: tuple[int, int] | None  # the seconds built with low variability


def _bump(t: np.ndarray, start: float, down: float, hold: float, up: float) -> np.ndarray:
    """From 0 to 1 in ``down`` seconds, flat for ``hold``, and back to 0 in ``up``. Smooth."""
    rise = np.clip((t - start) / down, 0, 1)
    fall = np.clip((t - start - down - hold) / up, 0, 1)
    return (1 - np.cos(np.pi * rise)) / 2 * (1 + np.cos(np.pi * fall)) / 2


def _gaps(rng: np.random.Generator, share: float) -> np.ndarray:
    missing = np.zeros(SECONDS, dtype=bool)
    while missing.mean() < share:
        start = int(rng.integers(0, SECONDS))
        missing[start : start + int(rng.integers(5, 121))] = True
    return missing


def _contractions(rng: np.random.Generator, hard: bool) -> tuple[list[tuple[float, float]], np.ndarray]:
    bells, start = [], float(rng.uniform(20, 200))
    while start < SECONDS - 120:
        length = float(rng.uniform(50, 110))
        bells.append((start, length))
        merged = hard and rng.random() < 0.15
        start += length * 0.8 if merged else max(length + 15, float(rng.uniform(120, 300)))
    low, high = (8, 25) if hard else (30, 70)
    return bells, rng.uniform(low, high, len(bells))


def invent(name: str, number: int, seeds: int = SEEDS) -> Trace:
    """Trace ``number`` of a set. Every event is true from where it was built to start to where it was built to end. The same arguments always give the same trace."""
    rng = np.random.default_rng([seeds, SETS.index(name), number])
    is_low = name == "low"
    low = (0, SECONDS if number % 2 else int(rng.uniform(35, 50) * 60)) if is_low else None
    noisy, gaps, hard = name not in ("clean", "low"), name in ("gaps", "hard"), name == "hard"
    t = np.arange(SECONDS, dtype=float)
    fine = np.arange(SECONDS * FS) / FS

    baseline = rng.uniform(115, 155) + rng.uniform(-5, 5) * t / SECONDS
    if hard and rng.random() < 0.5:
        step = rng.uniform(15, 25) * rng.choice([-1, 1])
        baseline = baseline + step * np.clip((t - rng.uniform(1200, 2400)) / 60, 0, 1)

    bells, heights = _contractions(rng, hard)
    change = np.zeros(SECONDS)
    busy = np.zeros(SECONDS, dtype=bool)
    falls: list[tuple[int, int, str]] = []
    accelerations: list[tuple[int, int]] = []

    def add(shape: np.ndarray, size: float) -> None:
        change[:] += shape * size
        busy[max(0, int(np.argmax(shape > 0)) - APART_SECONDS) : SECONDS - int(np.argmax(shape[::-1] > 0)) + APART_SECONDS] = True

    def is_free(start: float, end: float) -> bool:
        return start >= 0 and end < SECONDS and not busy[int(start) : int(end) + 1].any()

    if rng.random() < 0.25:
        down, length = rng.uniform(20, 60), rng.uniform(200, 420)
        start = rng.uniform(60, SECONDS - 700)
        up = rng.uniform(30, 90)
        add(_bump(t, start, down, length, up), -rng.uniform(25, 60))
        falls.append((round(start), round(start + down + length + up), "prolonged"))
    for start, length in bells:
        if rng.random() >= 0.5:
            continue
        peak = start + length / 2
        kind, depth = str(rng.choice(["quick", "slow", "slow, after the peak", "short"])), rng.uniform(20, 60)
        if low and low[0] <= peak < low[1] - 120 and rng.random() < 0.5:
            kind, depth = "shallow", rng.uniform(11, 14)
        if kind == "quick":
            down, hold, up = rng.uniform(8, 22), rng.uniform(15, 50), rng.uniform(10, 25)
            begin = start + rng.uniform(0, length / 2)
        elif kind == "short":
            down, hold, up, depth = rng.uniform(4, 9), rng.uniform(0, 6), rng.uniform(6, 14), rng.uniform(30, 60)
            begin = start + rng.uniform(0, length / 2)
        else:
            down, hold = rng.uniform(20, 40) if kind == "shallow" else max(32.0, length / 2), 0.0
            up = down
            begin = peak - down + (rng.uniform(25, 50) if kind == "slow, after the peak" else 0)
        end = begin + down + hold + up
        if is_free(begin, end):
            add(_bump(t, begin, down, hold, up), -depth)
            if end - begin >= EVENT_SECONDS:
                falls.append((round(begin), round(end), kind))
    for _ in range(0 if is_low else int(rng.integers(0, 9))):
        down, hold = rng.uniform(5, 15), rng.uniform(10, 40)
        start = rng.uniform(0, SECONDS - 80)
        if is_free(start, start + 2 * down + hold):
            add(_bump(t, start, down, hold, down), rng.uniform(18, 35))
            accelerations.append((round(start), round(start + 2 * down + hold)))
    if noisy:
        for _ in range(12):
            start = rng.uniform(0, SECONDS - 80)
            if is_free(start, start + 50):
                add(_bump(t, start, 10, 20, 10), rng.uniform(6, 11) * rng.choice([-1, 1]))
    curve = baseline + change

    width = np.full(fine.size, rng.uniform(6, 18))
    if low:
        width = np.where(fine < low[1], rng.uniform(1.5, 4.5), rng.uniform(8, 18))
    waves = sum(np.sin(2 * np.pi * fine / period + rng.uniform(0, 7)) for period in rng.uniform(8, 30, 3))
    fhr = np.interp(fine, t, curve) + width / 6 * waves + rng.normal(0, 2.0 if noisy else 0.3 if is_low else 0.7, fine.size)
    if noisy:
        for start in rng.integers(0, fine.size - 12, 10):
            fhr[start : start + int(rng.integers(4, 12))] += rng.uniform(20, 60) * rng.choice([-1, 1])
    if gaps:
        fhr[np.repeat(_gaps(rng, rng.uniform(0.10, 0.30) if hard else rng.uniform(0.05, 0.20)), FS)] = 0

    belt = noisy or is_low
    uc = 10.0 + (rng.uniform(-8, 20) * fine / SECONDS if belt else 0) + rng.normal(0, 2.0 if belt else 0.3, fine.size)
    contractions = []
    for (start, length), height in zip(bells, heights, strict=True):
        shape = np.where((fine >= start) & (fine < start + length), np.sin(np.pi * (fine - start) / length) ** 2, 0)
        uc = uc + height * shape
        contractions.append((round(start), round(start + length)))
    if hard:
        uc[np.repeat(_gaps(rng, 0.10), FS)] = 0
    return Trace(FS, fhr, np.clip(uc, 0, 127), baseline, curve, sorted(falls), sorted(accelerations), contractions, low)
