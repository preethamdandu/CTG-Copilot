"""One clear synthetic example of each reference category."""

from ctg.figo import figo_category


def test_category_i_normal_baseline_and_variability_without_late_or_variable() -> None:
    assert figo_category(baseline_bpm=140, variability_bpm=10, n_early=2) == "I"


def test_category_ii_tachycardia_with_otherwise_normal_features() -> None:
    assert figo_category(baseline_bpm=175, variability_bpm=10) == "II"


def test_category_ii_when_variability_is_present_and_there_is_a_late_deceleration() -> None:
    assert figo_category(baseline_bpm=140, variability_bpm=10, n_late=1) == "II"


def test_category_iii_absent_variability_with_late_decelerations() -> None:
    assert figo_category(baseline_bpm=140, variability_bpm=1, n_late=2) == "III"


def test_category_iii_absent_variability_with_bradycardia() -> None:
    assert figo_category(baseline_bpm=90, variability_bpm=0) == "III"


def test_bradycardia_with_moderate_variability_is_not_category_iii() -> None:
    assert figo_category(baseline_bpm=90, variability_bpm=10) == "II"


def test_absent_variability_alone_is_category_ii() -> None:
    assert figo_category(baseline_bpm=140, variability_bpm=1) == "II"
