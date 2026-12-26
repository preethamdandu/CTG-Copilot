"""Deterministic FIGO 2015 reference labels for evaluation.

This is not a diagnosis and not a quotation of the FIGO consensus. That
document is copyrighted. The labels are the FIGO 2015 names:
``normal``, ``suspicious``, and ``pathological``. NICHD Category I/II/III
is a different scheme and is not used here.

The rules are a short, reproducible mapping from measurements on the last
30–60 minutes of usable signal. A 10-minute feature window is too short
for the duration checks.

Pathological, if any of these hold:
- baseline under 100 bpm
- variability under 5 bpm for more than 50 minutes
- variability over 25 bpm for more than 30 minutes
- late or prolonged decelerations that repeat with more than half of
  contractions, spanning more than 30 minutes
- any deceleration lasting more than 5 minutes

Normal, only when none of the pathological findings hold and all of
these hold:
- baseline 110–160 bpm
- variability 5–25 bpm
- no late, variable, or prolonged decelerations

Suspicious is every remaining trace. The project uses the label as an
eval reference, not as ground truth.
"""

from __future__ import annotations

from typing import Literal

Category = Literal["normal", "suspicious", "pathological"]
CategoryReference2 = Literal["normal", "suspicious", "pathological", "undetermined"]


def figo_category(
    baseline_bpm: float,
    variability_bpm: float,
    reduced_variability_minutes: float = 0.0,
    increased_variability_minutes: float = 0.0,
    n_late: int = 0,
    n_variable: int = 0,
    n_prolonged: int = 0,
    n_early: int = 0,
    repetitive_late_or_prolonged: bool = False,
    late_or_prolonged_span_minutes: float = 0.0,
    longest_decel_minutes: float = 0.0,
) -> Category:
    """Map long-window measurements to normal, suspicious, or pathological.

    Parameters
    ----------
    baseline_bpm, variability_bpm:
        Baseline and variability on the reference segment.
    reduced_variability_minutes, increased_variability_minutes:
        Minutes in the reference segment with variability under 5 bpm or
        over 25 bpm.
    n_late, n_variable, n_prolonged, n_early:
        Deceleration counts on the reference segment. Early decelerations
        do not by themselves prevent a normal label.
    repetitive_late_or_prolonged:
        True when late or prolonged decelerations accompany more than half
        of the detected contractions.
    late_or_prolonged_span_minutes:
        Minutes from the first such deceleration to the last.
    longest_decel_minutes:
        Duration of the longest deceleration in the reference segment.
    """
    del n_early
    pathological = (
        baseline_bpm < 100.0
        or reduced_variability_minutes > 50.0
        or increased_variability_minutes > 30.0
        or (
            repetitive_late_or_prolonged
            and late_or_prolonged_span_minutes > 30.0
            and (n_late + n_prolonged) > 0
        )
        or longest_decel_minutes > 5.0
    )
    if pathological:
        return "pathological"
    reassuring_baseline = 110.0 <= baseline_bpm <= 160.0
    moderate_variability = 5.0 <= variability_bpm <= 25.0
    no_concerning_decels = n_late == 0 and n_variable == 0 and n_prolonged == 0
    if reassuring_baseline and moderate_variability and no_concerning_decels:
        return "normal"
    return "suspicious"


def figo_category_reference2(
    baseline_bpm: float,
    variability_bpm: float,
    reduced_variability_minutes: float = 0.0,
    increased_variability_minutes: float = 0.0,
    n_late: int = 0,
    n_variable: int = 0,
    n_prolonged: int = 0,
    repetitive_concerning: bool | None = False,
    repetitive_late_or_prolonged: bool | None = False,
    late_or_prolonged_span_minutes: float = 0.0,
    longest_decel_minutes: float = 0.0,
) -> CategoryReference2:
    """Reference-2 label. ``None`` means repetition could not be judged.

    Non-repetition pathological rules still apply. Undetermined is used only
    when the category depends on repetition and repetition cannot be judged.
    A trace with no late, variable, or prolonged decelerations does not
    depend on repetition.
    """
    reduced_variability = variability_bpm < 5.0 or reduced_variability_minutes > 0.0
    span_limit = 20.0 if reduced_variability else 30.0
    certain_pathological = (
        baseline_bpm < 100.0
        or reduced_variability_minutes > 50.0
        or increased_variability_minutes > 30.0
        or longest_decel_minutes > 5.0
    )
    if certain_pathological:
        return "pathological"
    repetition_pathological = (
        repetitive_late_or_prolonged is True
        and late_or_prolonged_span_minutes > span_limit
        and (n_late + n_prolonged) > 0
    )
    if repetition_pathological:
        return "pathological"
    concerning = n_late > 0 or n_variable > 0 or n_prolonged > 0
    if concerning and (
        repetitive_concerning is None or repetitive_late_or_prolonged is None
    ):
        return "undetermined"
    reassuring_baseline = 110.0 <= baseline_bpm <= 160.0
    moderate_variability = 5.0 <= variability_bpm <= 25.0
    no_repetitive_decelerations = (not concerning) or repetitive_concerning is False
    if reassuring_baseline and moderate_variability and no_repetitive_decelerations:
        return "normal"
    return "suspicious"
