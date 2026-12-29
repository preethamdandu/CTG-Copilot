"""Invented one-hour recordings with known events. The rules are in docs/accuracy_rules.md.

This file does not use the measuring code, so that the test is not circular. No patient data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SETS = ("clean", "noisy", "gaps", "hard")
FS = 4
SECONDS = 3600
EVENT_BPM, EVENT_SECONDS = 15, 15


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


def _bump(t: np.ndarray, start: float, down: float, hold: float, up: float) -> np.ndarray:
    """From 0 to 1 in ``down`` seconds, flat for ``hold``, and back to 0 in ``up``. Smooth."""
    rise = np.clip((t - start) / down, 0, 1)
    fall = np.clip((t - start - down - hold) / up, 0, 1)
    return (1 - np.cos(np.pi * rise)) / 2 * (1 + np.cos(np.pi * fall)) / 2


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2], strict=True)]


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


def invent(name: str, number: int) -> Trace:
    """Trace ``number`` of a set. The same arguments always give the same trace."""
    rng = np.random.default_rng([SETS.index(name), number])
    noisy, gaps, hard = name != "clean", name in ("gaps", "hard"), name == "hard"
    t = np.arange(SECONDS, dtype=float)
    fine = np.arange(SECONDS * FS) / FS

    baseline = rng.uniform(115, 155) + rng.uniform(-5, 5) * t / SECONDS
    if hard and rng.random() < 0.5:
        step = rng.uniform(15, 25) * rng.choice([-1, 1])
        baseline = baseline + step * np.clip((t - rng.uniform(1200, 2400)) / 60, 0, 1)

    bells, heights = _contractions(rng, hard)
    change = np.zeros(SECONDS)
    busy = np.zeros(SECONDS, dtype=bool)
    kinds: list[tuple[float, str]] = []

    def add(shape: np.ndarray, size: float) -> None:
        change[:] += shape * size
        busy[max(0, int(np.argmax(shape > 0)) - 60) : SECONDS - int(np.argmax(shape[::-1] > 0)) + 60] = True

    def is_free(start: float, end: float) -> bool:
        return start >= 0 and end < SECONDS and not busy[int(start) : int(end) + 1].any()

    if rng.random() < 0.25:
        down, length = rng.uniform(20, 60), rng.uniform(200, 420)
        start = rng.uniform(60, SECONDS - 700)
        add(_bump(t, start, down, length, rng.uniform(30, 90)), -rng.uniform(25, 60))
        kinds.append((start + down, "prolonged"))
    for start, length in bells:
        if rng.random() >= 0.4:
            continue
        peak = start + length / 2
        kind = str(rng.choice(["variable", "early", "late"]))
        if kind == "variable":
            down, hold, up = rng.uniform(8, 22), rng.uniform(15, 50), rng.uniform(10, 25)
            begin = start + rng.uniform(0, length / 2)
        else:
            down, hold = max(32.0, length / 2), 0.0
            up = down
            begin = peak - down + (rng.uniform(25, 50) if kind == "late" else 0)
        if is_free(begin, begin + down + hold + up):
            add(_bump(t, begin, down, hold, up), -rng.uniform(20, 60))
            kinds.append((begin + down, kind))
    for _ in range(int(rng.integers(0, 9))):
        down, hold = rng.uniform(5, 15), rng.uniform(10, 40)
        start = rng.uniform(0, SECONDS - 80)
        if is_free(start, start + 2 * down + hold):
            add(_bump(t, start, down, hold, down), rng.uniform(18, 35))
    if noisy:
        for _ in range(12):
            start = rng.uniform(0, SECONDS - 80)
            if is_free(start, start + 50):
                add(_bump(t, start, 10, 20, 10), rng.uniform(6, 11) * rng.choice([-1, 1]))
    curve = baseline + change

    falls = []
    for a, b in _runs(change <= -EVENT_BPM):
        if b - a >= EVENT_SECONDS:
            kind = min(kinds, key=lambda one: abs(one[0] - (a + int(np.argmin(change[a:b])))))[1]
            falls.append((a, b, "prolonged" if b - a > 180 else "variable" if kind == "prolonged" else kind))
    accelerations = [(a, b) for a, b in _runs(change >= EVENT_BPM) if b - a >= EVENT_SECONDS]

    width = rng.uniform(6, 18)
    waves = sum(np.sin(2 * np.pi * fine / period + rng.uniform(0, 7)) for period in rng.uniform(8, 30, 3))
    fhr = np.interp(fine, t, curve) + width / 6 * waves + rng.normal(0, 2.0 if noisy else 0.7, fine.size)
    if noisy:
        for start in rng.integers(0, fine.size - 12, 10):
            fhr[start : start + int(rng.integers(4, 12))] += rng.uniform(20, 60) * rng.choice([-1, 1])
    if gaps:
        fhr[np.repeat(_gaps(rng, rng.uniform(0.10, 0.30) if hard else rng.uniform(0.05, 0.20)), FS)] = 0

    uc = 10.0 + (rng.uniform(-8, 20) * fine / SECONDS if noisy else 0) + rng.normal(0, 2.0 if noisy else 0.3, fine.size)
    contractions = []
    for (start, length), height in zip(bells, heights, strict=True):
        shape = np.where((fine >= start) & (fine < start + length), np.sin(np.pi * (fine - start) / length) ** 2, 0)
        uc = uc + height * shape
        inside = np.flatnonzero(shape >= 0.3) / FS
        contractions.append((int(inside[0]), int(np.ceil(inside[-1]))))
    if hard:
        uc[np.repeat(_gaps(rng, 0.10), FS)] = 0
    return Trace(FS, fhr, np.clip(uc, 0, 127), baseline, curve, falls, accelerations, contractions)
