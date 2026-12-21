"""Deterministic Category I / II / III reference for evaluation.

This is not a diagnosis and not a quotation of the FIGO or NICHD documents.
Those texts are copyrighted. The rules below are a short, reproducible
mapping from numbers we compute onto the three-tier labels:

* **III** — variability under 2 bpm, and at least one of: a late
  deceleration, a variable deceleration, a prolonged deceleration, or
  baseline under 110 bpm.
* **I** — baseline 110–160 bpm, variability 5–25 bpm, and no late,
  variable, or prolonged decelerations. Early decelerations do not
  change this label.
* **II** — every remaining combination.

"Recurrent" (half of contractions) is not applied. In this 10-minute
reference, one qualifying deceleration is enough. The project uses the
result as an eval reference, not as ground truth.
"""

from __future__ import annotations

from typing import Literal

Category = Literal["I", "II", "III"]


def figo_category(
    baseline_bpm: float,
    variability_bpm: float,
    n_late: int = 0,
    n_variable: int = 0,
    n_prolonged: int = 0,
    n_early: int = 0,
) -> Category:
    """Map baseline, variability, and deceleration counts to I, II, or III.

    Parameters
    ----------
    baseline_bpm:
        Estimated baseline fetal heart rate in beats per minute.
    variability_bpm:
        Variability amplitude in beats per minute (see
        :func:`ctg.features.variability_bpm`).
    n_late, n_variable, n_prolonged, n_early:
        Counts of those decelerations inside the analysis window.
        ``n_early`` does not change the label; it is accepted so callers
        can pass the whole deceleration vector.
    """
    del n_early  # early decelerations are allowed in every non-III label
    absent_variability = variability_bpm < 2.0
    abnormal_baseline = baseline_bpm < 110.0
    has_nonreassuring_decel = n_late > 0 or n_variable > 0 or n_prolonged > 0
    if absent_variability and (has_nonreassuring_decel or abnormal_baseline):
        return "III"
    reassuring_baseline = 110.0 <= baseline_bpm <= 160.0
    moderate_variability = 5.0 <= variability_bpm <= 25.0
    if reassuring_baseline and moderate_variability and not has_nonreassuring_decel:
        return "I"
    return "II"
