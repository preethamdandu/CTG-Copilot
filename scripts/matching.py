"""Pair the events of two readers. The rule is in docs/accuracy_rules.md, "Scoring", 1."""

from __future__ import annotations

from collections.abc import Sequence


def pair(first: Sequence[tuple[float, float]], second: Sequence[tuple[float, float]]) -> list[tuple[int, int]]:
    """Positions of the events that belong together, the longest shared time first."""
    shared = []
    for i, (a, b) in enumerate(first):
        for j, (c, d) in enumerate(second):
            both = min(b, d) - max(a, c)
            if both > 0 and 2 * both >= min(b - a, d - c):
                shared.append((-both, i, j))
    pairs: list[tuple[int, int]] = []
    for _both, i, j in sorted(shared):
        if all(i != k and j != m for k, m in pairs):
            pairs.append((i, j))
    return pairs
