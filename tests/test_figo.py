"""Clear examples of the FIGO 2015 reference labels."""

from ctg.figo import figo_category, figo_category_reference2


def test_normal_baseline_variability_and_no_concerning_decelerations() -> None:
    assert figo_category(baseline_bpm=140, variability_bpm=10, n_early=2) == "normal"


def test_suspicious_tachycardia_without_a_pathological_finding() -> None:
    assert figo_category(baseline_bpm=175, variability_bpm=10) == "suspicious"


def test_suspicious_when_one_late_deceleration_is_not_repetitive_for_30_minutes() -> None:
    assert (
        figo_category(
            baseline_bpm=140,
            variability_bpm=10,
            n_late=1,
            repetitive_late_or_prolonged=False,
            late_or_prolonged_span_minutes=2,
        )
        == "suspicious"
    )


def test_pathological_baseline_under_100() -> None:
    assert figo_category(baseline_bpm=90, variability_bpm=10) == "pathological"


def test_pathological_reduced_variability_for_more_than_50_minutes() -> None:
    assert (
        figo_category(
            baseline_bpm=140,
            variability_bpm=3,
            reduced_variability_minutes=55,
        )
        == "pathological"
    )


def test_pathological_repetitive_late_decelerations_spanning_more_than_30_minutes() -> None:
    assert (
        figo_category(
            baseline_bpm=140,
            variability_bpm=10,
            n_late=8,
            repetitive_late_or_prolonged=True,
            late_or_prolonged_span_minutes=40,
        )
        == "pathological"
    )


def test_reference2_normal_allows_nonrepetitive_decelerations() -> None:
    assert (
        figo_category_reference2(
            baseline_bpm=140,
            variability_bpm=10,
            n_variable=3,
            repetitive_concerning=False,
            repetitive_late_or_prolonged=False,
        )
        == "normal"
    )


def test_reference2_undetermined_only_when_repetition_cannot_be_judged() -> None:
    assert (
        figo_category_reference2(
            baseline_bpm=140,
            variability_bpm=10,
            n_late=2,
            repetitive_concerning=None,
            repetitive_late_or_prolonged=None,
            late_or_prolonged_span_minutes=40,
        )
        == "undetermined"
    )
    assert (
        figo_category_reference2(
            baseline_bpm=90,
            variability_bpm=10,
            n_late=2,
            repetitive_concerning=None,
            repetitive_late_or_prolonged=None,
        )
        == "pathological"
    )
    assert (
        figo_category_reference2(
            baseline_bpm=140,
            variability_bpm=10,
            repetitive_concerning=None,
            repetitive_late_or_prolonged=None,
        )
        == "normal"
    )


def test_reference2_uses_20_minutes_when_variability_is_reduced() -> None:
    assert (
        figo_category_reference2(
            baseline_bpm=140,
            variability_bpm=4,
            reduced_variability_minutes=10,
            n_late=4,
            repetitive_concerning=True,
            repetitive_late_or_prolonged=True,
            late_or_prolonged_span_minutes=21,
        )
        == "pathological"
    )
    assert (
        figo_category_reference2(
            baseline_bpm=140,
            variability_bpm=12,
            n_late=4,
            repetitive_concerning=True,
            repetitive_late_or_prolonged=True,
            late_or_prolonged_span_minutes=21,
        )
        == "suspicious"
    )


def test_reduced_variability_under_50_minutes_is_suspicious_not_pathological() -> None:
    assert (
        figo_category(
            baseline_bpm=140,
            variability_bpm=3,
            reduced_variability_minutes=20,
        )
        == "suspicious"
    )
