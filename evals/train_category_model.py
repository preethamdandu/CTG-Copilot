"""Choose, estimate and freeze the v6 category model. The rule is fixed in evals/PROTOCOL.md.

    python -m evals.train_category_model

Development records and half A only. Half B is refused. No language model is called.
Research and education only — not medical advice.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from agent.category_model import CATEGORIES, COLUMNS, DOUBT_MARGIN, MODEL_PATH, model_values
from ctg.annotations import consensus_table
from ctg.config import repo_root
from ctg.sealed import refuse_half_b
from evals.pathological_misses import dev_annotation_rows, paired, summarize

SEED = 0
OUTER_SPLITS, OUTER_REPEATS = 5, 10
INNER_SPLITS, INNER_REPEATS = 5, 3
MIN_RECALL, MAX_FALSE_ALARM_RATE, TOLERANCE = 0.40, 0.15, 0.01
RESULTS = repo_root() / "evals" / "results"
REPORT_PATH = RESULTS / "category_model_v6_nested_cv.json"
V4_RUNS = ("v4_inputs5_dev_run1.json", "v4_inputs5_locked_half_a.json")


def _pipeline(model: Any, *, scale: bool = False) -> Pipeline:
    steps: list[tuple[str, Any]] = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if scale:
        steps.append(("scale", StandardScaler()))
    return Pipeline([*steps, ("model", model)])


def candidates() -> dict[str, Pipeline]:
    """In the order of the rule: simplest first."""
    common = {"class_weight": "balanced", "random_state": SEED}
    out = {
        f"logistic_regression C={c}": _pipeline(LogisticRegression(alpha=1 / c, max_iter=5000, **common), scale=True)
        for c in (0.01, 0.1, 1.0, 10.0)
    }
    out |= {
        f"decision_tree depth={d}": _pipeline(DecisionTreeClassifier(max_depth=d, min_samples_leaf=10, **common))
        for d in (2, 3, 4)
    }
    return out | {
        f"random_forest depth={d}": _pipeline(
            RandomForestClassifier(n_estimators=200, max_depth=d, min_samples_leaf=5, n_jobs=1, **common)
        )
        for d in (3, 5)
    }


def rates(truth: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    recalls = [float(np.mean(pred[truth == c] == c)) for c in CATEGORIES]
    return {
        "balanced_accuracy": float(np.mean(recalls)),
        "pathological_recall": recalls[2],
        "false_alarm_rate": float(np.mean(pred[truth != "pathological"] == "pathological")),
    }


def pick(scores: dict[str, dict[str, float]]) -> tuple[str, bool]:
    """Apply the rule. Also says whether any candidate met both limits."""
    kept = [
        name
        for name, s in scores.items()
        if s["pathological_recall"] >= MIN_RECALL and s["false_alarm_rate"] <= MAX_FALSE_ALARM_RATE
    ]
    pool = kept or list(scores)
    best = max(scores[name]["balanced_accuracy"] for name in pool)
    return next(n for n in pool if scores[n]["balanced_accuracy"] >= best - TOLERANCE), bool(kept)


def select(x: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    """Choose a candidate from these records alone."""
    splitter = RepeatedStratifiedKFold(n_splits=INNER_SPLITS, n_repeats=INNER_REPEATS, random_state=SEED)
    folds = list(splitter.split(x, y))
    scores = {}
    for name, model in candidates().items():
        pred = np.empty((INNER_REPEATS, len(y)), dtype=object)
        for k, (train, test) in enumerate(folds):
            pred[k // INNER_SPLITS, test] = clone(model).fit(x[train], y[train]).predict(x[test])
        each = [rates(y, row) for row in pred]
        scores[name] = {key: float(np.mean([r[key] for r in each])) for key in each[0]}
    winner, met = pick(scores)
    return {"winner": winner, "limits_met": met, "scores": scores}


def outer_fold(args: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]) -> tuple[str, bool, np.ndarray]:
    """Choose and fit on the training part only, then give probabilities for the held-out part."""
    x, y, train, test = args
    chosen = select(x[train], y[train])
    model = clone(candidates()[chosen["winner"]]).fit(x[train], y[train])
    order = [list(model.classes_).index(c) for c in CATEGORIES]
    return chosen["winner"], chosen["limits_met"], model.predict_proba(x[test])[:, order]


def load_labels(ids: list[str]) -> list[str]:
    refuse_half_b(ids)
    table = consensus_table(dev_annotation_rows(set(ids)))
    return [str(table[i]["eval_step2"]["consensus"]) for i in ids]


def doubt_summary(chance: np.ndarray, right: np.ndarray, no_signal: np.ndarray) -> dict[str, Any]:
    """How often marked and unmarked answers are right, over all repeats."""
    ranked = np.sort(chance, axis=2)
    marked = (ranked[:, :, 2] - ranked[:, :, 1] < DOUBT_MARGIN) | no_signal
    return {
        "share_marked": float(marked.mean()),
        "right_when_marked": float(right[marked].mean()) if marked.any() else None,
        "right_when_not_marked": float(right[~marked].mean()),
    }


def main() -> None:
    for path in (MODEL_PATH, REPORT_PATH):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    runs = [json.loads((RESULTS / name).read_text())["cases"] for name in V4_RUNS]
    v4 = {str(row["record_id"]): row["model_category"] for rows in runs for row in rows}
    ids = sorted(v4, key=int)
    if [len(rows) for rows in runs] != [125, 165] or len(ids) != 290:
        raise ValueError("expected 125 development and 165 half A records")
    labels = load_labels(ids)
    saved = {str(row["record_id"]): row["consensus_step2"] for row in runs[0]}
    if any(saved.get(i, label) != label for i, label in zip(ids, labels, strict=True)):
        raise ValueError("a development label differs from the saved run")
    y = np.asarray(labels, dtype=object).astype(str)
    workers = max(1, (os.cpu_count() or 2) // 2)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        values = list(pool.map(model_values, ids, chunksize=8))
        x = np.asarray([[row[name] for name in COLUMNS] for row in values])
        splitter = RepeatedStratifiedKFold(n_splits=OUTER_SPLITS, n_repeats=OUTER_REPEATS, random_state=SEED)
        folds = list(splitter.split(x, y))
        fitted = list(pool.map(outer_fold, [(x, y, train, test) for train, test in folds]))
    chance = np.empty((OUTER_REPEATS, len(y), 3))
    for k, ((_train, test), (_name, _met, part)) in enumerate(zip(folds, fitted, strict=True)):
        chance[k // OUTER_SPLITS, test] = part
    pred = np.asarray(CATEGORIES, dtype=object)[chance.argmax(axis=2)]
    old = np.asarray([[v4[i] for i in ids]], dtype=object)
    half_a = np.isin(ids, [str(row["record_id"]) for row in runs[1]])
    chosen = select(x, y)
    final = clone(candidates()[chosen["winner"]]).fit(x, y)
    model = {
        "pipeline": final,
        "columns": list(COLUMNS),
        "medians": final.named_steps["impute"].statistics_.tolist(),
        "winner": chosen["winner"],
        "training_record_ids": ids,
    }
    report = {
        "disclaimer": "Research and education only — not medical advice.",
        "note": "Development result from nested cross-validation. Not a test result.",
        "n_records": len(ids),
        "class_counts": dict(Counter(labels)),
        "columns": list(COLUMNS),
        "nested": {
            **summarize(pred, labels),
            "recall": {c: float((pred[:, y == c] == c).mean()) for c in CATEGORIES},
            "mean_table": {
                t: {p: float((pred[:, y == t] == p).sum(axis=1).mean()) for p in CATEGORIES} for t in CATEGORIES
            },
            "winners_in_outer_folds": dict(Counter(name for name, _met, _part in fitted)),
            "folds_where_limits_were_met": sum(met for _name, met, _part in fitted),
            "by_group": {
                name: rates_mean(y[mask], pred[:, mask]) for name, mask in (("dev", ~half_a), ("half_a", half_a))
            },
            "doubt": doubt_summary(chance, pred == y, np.isnan(x[:, COLUMNS.index("baseline_bpm")])),
        },
        "v4_same_records": summarize(old, labels),
        "nested_minus_v4": paired(old, pred, labels),
        "final_choice": chosen,
    }
    with REPORT_PATH.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    joblib.dump(model, MODEL_PATH)
    print(json.dumps({k: v for k, v in report.items() if k != "columns"}, indent=1))


def rates_mean(truth: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    each = [rates(truth, row) for row in pred]
    return {"n": int(truth.size), **{key: float(np.mean([r[key] for r in each])) for key in each[0]}}


if __name__ == "__main__":
    main()
