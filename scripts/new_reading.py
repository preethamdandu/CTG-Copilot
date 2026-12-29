"""The rules of the candidate versions, for scoring. What the winner needs is in viewer/next_reading.py. Here is the trained weight of version 4.

Written down in docs/expert_versions.md before they were scored. The website does not use this file. Research only, not for clinical use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from viewer import measure
from viewer.next_reading import LEAST_WEIGHT, STEP, curves, find_falls, find_rises, median_line, movement

__all__ = ["LEAST_WEIGHT", "curves", "features", "find_falls", "find_rises", "measure", "median_line", "train"]

FIRST_LINE: dict[str, Any] = {"window": 900, "steady": 15, "trim": 18}
MEANS = (60, 180, 600, 1200)  # seconds


def features(rate: np.ndarray) -> np.ndarray:
    """One row per second for the trained weight. Rows without a 15-second mean are 0."""
    smooth = measure.moving_mean(rate, measure.SMOOTH_SECONDS)
    line = median_line(rate, **FIRST_LINE)
    line = np.interp(np.arange(rate.size), np.arange(line.size) * STEP, line)
    apart = [(smooth - line) / 10]
    for width in MEANS:
        valid = np.isfinite(rate)
        kernel = np.ones(min(width, rate.size))
        slow = np.convolve(np.where(valid, rate, 0.0), kernel, "same") / np.maximum(np.convolve(valid, kernel, "same"), 1)
        apart.append((smooth - slow) / 10)
    moved = [np.minimum(movement(rate), 60) / 10]
    low, high = measure._lowest(smooth, 301), -measure._lowest(-smooth, 301)
    moved.append(np.minimum(np.where(np.isfinite(low) & np.isfinite(high), high - low, 60), 60) / 10)
    change = np.abs(np.r_[smooth[15:], np.full(15, np.nan)] - np.r_[np.full(15, np.nan), smooth[:-15]]) / 10
    table = np.column_stack([*apart, *(np.abs(a) for a in apart), *(a**2 for a in apart), *moved, np.where(np.isfinite(change), change, 0.0)])
    return np.where(np.isfinite(smooth)[:, None], table, 0.0)


@dataclass(frozen=True)
class Model:
    """Logistic regression for the chance that a second is baseline."""

    middle: np.ndarray
    scale: np.ndarray
    weights: np.ndarray  # the last one is the constant

    def chance(self, table: np.ndarray) -> np.ndarray:
        score = (table - self.middle) / self.scale @ self.weights[:-1] + self.weights[-1]
        return 1 / (1 + np.exp(-np.clip(score, -30, 30)))


def train(table: np.ndarray, baseline: np.ndarray, penalty: float = 1.0, steps: int = 25) -> Model:
    """Newton steps on the penalised likelihood. ``baseline`` is 1 where the experts marked no event."""
    middle, scale = table.mean(axis=0), np.maximum(table.std(axis=0), 1e-6)
    x = np.column_stack([(table - middle) / scale, np.ones(len(table))])
    ridge = np.diag(np.r_[np.full(table.shape[1], penalty), 1e-6])
    weights = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(x @ weights, -30, 30)))
        step = np.linalg.solve(x.T @ (x * (p * (1 - p))[:, None]) + ridge, x.T @ (baseline - p) - ridge @ weights)
        weights = weights + step
        if np.abs(step).max() < 1e-6:
            break
    return Model(middle, scale, weights)
