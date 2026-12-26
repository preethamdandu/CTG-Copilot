"""Hand-calculated classification metrics and scikit-learn checks."""

from sklearn.metrics import (
    balanced_accuracy_score,
    cohen_kappa_score,
    precision_score,
    recall_score,
)

from evals.metrics import (
    balanced_accuracy,
    bootstrap_balanced_accuracy_ci,
    class_precision,
    class_recall,
    confusion_counts,
    quadratic_weighted_kappa,
    score_label_pair,
    score_rows,
)

# Hand example:
# true  N N S P P P
# pred  N S S P S P
# recalls: N 1/2, S 1/1, P 2/3
# balanced accuracy = (0.5 + 1 + 2/3) / 3 = 13/18
TRUE = ["normal", "normal", "suspicious", "pathological", "pathological", "pathological"]
PRED = ["normal", "suspicious", "suspicious", "pathological", "suspicious", "pathological"]
IDS = {"normal": 0, "suspicious": 1, "pathological": 2}


def test_balanced_accuracy_matches_hand_calculation_and_sklearn() -> None:
    hand = (0.5 + 1.0 + 2.0 / 3.0) / 3.0
    assert abs(balanced_accuracy(TRUE, PRED) - hand) < 1e-12
    sklearn_value = float(
        balanced_accuracy_score([IDS[x] for x in TRUE], [IDS[x] for x in PRED])
    )
    assert abs(balanced_accuracy(TRUE, PRED) - sklearn_value) < 1e-12


def test_recall_precision_and_table_match_hand_calculation() -> None:
    recall = class_recall(TRUE, PRED)
    precision = class_precision(TRUE, PRED)
    assert recall == {"normal": 0.5, "suspicious": 1.0, "pathological": 2.0 / 3.0}
    assert precision == {"normal": 1.0, "suspicious": 1.0 / 3.0, "pathological": 1.0}
    assert confusion_counts(TRUE, PRED) == [[1, 1, 0], [0, 1, 0], [0, 1, 2]]
    sklearn_recall = recall_score(
        [IDS[x] for x in TRUE], [IDS[x] for x in PRED], labels=[0, 1, 2], average=None
    )
    sklearn_precision = precision_score(
        [IDS[x] for x in TRUE], [IDS[x] for x in PRED], labels=[0, 1, 2], average=None
    )
    assert list(recall.values()) == [float(x) for x in sklearn_recall]
    assert list(precision.values()) == [float(x) for x in sklearn_precision]


def test_quadratic_weighted_kappa_matches_sklearn() -> None:
    expected = float(
        cohen_kappa_score(
            [IDS[x] for x in TRUE],
            [IDS[x] for x in PRED],
            weights="quadratic",
            labels=[0, 1, 2],
        )
    )
    assert abs(quadratic_weighted_kappa(TRUE, PRED) - expected) < 1e-12
    # Perfect agreement is 1. A one-step miss is less severe than a two-step miss.
    assert quadratic_weighted_kappa(TRUE, TRUE) == 1.0
    one_step = ["suspicious", "normal", "suspicious", "pathological", "pathological", "pathological"]
    two_step = ["pathological", "normal", "suspicious", "pathological", "pathological", "pathological"]
    assert quadratic_weighted_kappa(TRUE, one_step) > quadratic_weighted_kappa(TRUE, two_step)


def test_bootstrap_ci_is_deterministic_and_covers_the_point() -> None:
    low, high = bootstrap_balanced_accuracy_ci(TRUE, PRED, n_bootstrap=2000, seed=0)
    again = bootstrap_balanced_accuracy_ci(TRUE, PRED, n_bootstrap=2000, seed=0)
    assert (low, high) == again
    point = balanced_accuracy(TRUE, PRED)
    assert low <= point <= high
    # A resample can omit a class. Missing-class recall is 0, so even perfect
    # labels on this 6-row set can produce a bootstrap value below 1.
    assert balanced_accuracy(TRUE, TRUE) == 1.0
    perfect_low, perfect_high = bootstrap_balanced_accuracy_ci(TRUE, TRUE, n_bootstrap=200, seed=0)
    assert perfect_low <= 1.0
    assert perfect_high == 1.0


def test_metric_names_say_model_only_or_after_floor() -> None:
    model_metrics = score_label_pair(TRUE, PRED, "model_only")
    floor_metrics = score_label_pair(TRUE, TRUE, "after_floor")
    for name in model_metrics:
        assert name.startswith("model_only_")
    for name in floor_metrics:
        assert name.startswith("after_floor_")
    rows = [
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": truth,
            "model_category": pred,
            "final_category": truth,
            "risk_level": "medium",
            "citations": [],
            "recommended_actions": [],
        }
        for truth, pred in zip(TRUE, PRED, strict=True)
    ]
    scored = score_rows(rows)
    assert scored["model_only_balanced_accuracy"] == balanced_accuracy(TRUE, PRED)
    assert scored["after_floor_balanced_accuracy"] == 1.0
    assert scored["model_only_balanced_accuracy"] != scored["after_floor_balanced_accuracy"]
    for key in scored:
        if "balanced_accuracy" in key or "quadratic_weighted_kappa" in key or key.endswith("_recall") or key.endswith("_precision"):
            assert key.startswith("model_only_") or key.startswith("after_floor_")
