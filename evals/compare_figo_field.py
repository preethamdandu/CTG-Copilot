"""Compare the v5 model's strict FIGO result with reference-2, after a run. Not shown to the model."""

from __future__ import annotations

from collections import Counter
from typing import Any

LEVELS = ("normal", "suspicious", "pathological", "undetermined")


def compare_figo_field(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Pairs are (model strict FIGO result, reference-2). ``undetermined`` is a level of its own."""
    for pair in pairs:
        if not set(pair) <= set(LEVELS):
            raise ValueError(f"unknown FIGO result: {pair}")
    counts = Counter(pairs)
    determined = [(m, r) for m, r in pairs if "undetermined" not in (m, r)]
    return {
        "n": len(pairs),
        "n_agree": sum(m == r for m, r in pairs),
        "n_both_determined": len(determined),
        "n_agree_both_determined": sum(m == r for m, r in determined),
        "table_reference2_by_model": {r: {m: counts[(m, r)] for m in LEVELS} for r in LEVELS},
    }
