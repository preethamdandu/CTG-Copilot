"""Hand-calculated checks for the pathological-miss analysis."""

import numpy as np
import pytest

from evals.pathological_misses import bar, decision, paired, summarize

LABELS = ["normal", "normal", "suspicious", "pathological", "pathological"]
N, S, P = "normal", "suspicious", "pathological"
PRED = np.array([[N, P, S, P, S], [N, N, S, P, P]], dtype=object)


def test_summary_is_the_mean_over_repeats() -> None:
    out = summarize(PRED, LABELS)
    assert out["found_by_repeat"] == [1, 2]
    assert out["false_alarms_by_repeat"] == [1, 0]
    assert out["found_mean"] == 1.5
    assert out["pathological_recall"] == pytest.approx(0.75)
    assert out["false_alarm_rate"] == pytest.approx(0.5 / 3)
    assert out["balanced_accuracy"] == pytest.approx((0.75 + 1.0 + 0.75) / 3)


def test_two_class_balanced_accuracy_ignores_the_absent_class() -> None:
    out = summarize(np.array([[S, P, P, S]], dtype=object), [S, S, P, P])
    assert out["balanced_accuracy"] == pytest.approx(0.5)


def test_paired_difference_of_identical_answers_is_zero() -> None:
    out = paired(PRED, PRED, LABELS)
    assert out["balanced_accuracy"] == {"difference": 0.0, "ci95": [0.0, 0.0]}


def test_limits_are_exact_and_borderline_is_within_one_record() -> None:
    assert bar([8] * 10, [15] * 10)["meets_bar"] is True
    assert bar([8] * 10, [15] * 10)["borderline"] is True
    # 15.8 rounds to 15% but is above 15.75.
    assert bar([12] * 10, [16] * 8 + [15] * 2)["meets_bar"] is False
    assert bar([7] * 1 + [8] * 9, [5] * 10)["meets_bar"] is False
    assert bar([12] * 10, [10] * 10) == {
        "meets_recall": True, "meets_false_alarms": True, "meets_bar": True, "borderline": False,
    }


def test_decision_follows_the_committed_rule() -> None:
    assert decision(True, False).startswith("A meets")
    assert decision(True, True).startswith("A meets")
    assert decision(False, True).startswith("only B")
    assert decision(False, False).startswith("neither")
