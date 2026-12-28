"""The last accuracy attempt: train on the experts' vote shares. Rule: evals/PROTOCOL.md.

    python -m evals.train_vote_shares

Same records, inputs, candidates, folds and selection rule as evals/train_category_model.py.
Development records and half A only. Research and education only — not medical advice.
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
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline

from agent.category_model import CATEGORIES, COLUMNS, load_category_model, model_values
from ctg.annotations import consensus_table
from ctg.sealed import refuse_half_b
from evals.pathological_misses import dev_annotation_rows, paired, summarize
from evals.train_category_model import (
    INNER_REPEATS,
    INNER_SPLITS,
    MAX_FALSE_ALARM_RATE,
    OUTER_REPEATS,
    OUTER_SPLITS,
    REPORT_PATH,
    RESULTS,
    SEED,
    candidates,
    outer_fold,
    pick,
    rates,
    rates_mean,
)


OUT = RESULTS / "vote_share_nested_cv.json"
MODEL_OUT = RESULTS / "category_model_vote_shares.joblib"
MIN_GAIN = 0.02


def fit(pipeline: Pipeline, x: np.ndarray, shares: np.ndarray) -> Pipeline:
    """Fit on one weighted row per class with a vote. Each class has the same total weight."""
    steps = [(name, clone(step)) for name, step in pipeline.steps]
    inputs = x
    for _name, step in steps[:-1]:
        inputs = step.fit_transform(inputs)
    row, column = np.nonzero(shares)
    weight = shares[row, column] / shares.sum(axis=0)[column]
    weight *= len(x) / weight.sum()
    steps[-1][1].set_params(class_weight=None).fit(
        inputs[row], np.asarray(CATEGORIES)[column], sample_weight=weight
    )
    return Pipeline(steps)


def select(x: np.ndarray, y: np.ndarray, shares: np.ndarray) -> dict[str, Any]:
    """The v6 rule. Votes train, the majority label scores."""
    splitter = RepeatedStratifiedKFold(n_splits=INNER_SPLITS, n_repeats=INNER_REPEATS, random_state=SEED)
    folds = list(splitter.split(x, y))
    scores = {}
    for name, model in candidates().items():
        pred = np.empty((INNER_REPEATS, len(y)), dtype=object)
        for k, (train, test) in enumerate(folds):
            pred[k // INNER_SPLITS, test] = fit(model, x[train], shares[train]).predict(x[test])
        each = [rates(y, row) for row in pred]
        scores[name] = {key: float(np.mean([r[key] for r in each])) for key in each[0]}
    winner, met = pick(scores)
    return {"winner": winner, "limits_met": met, "scores": scores}


def vote_fold(args: tuple[np.ndarray, ...]) -> tuple[str, bool, np.ndarray]:
    x, y, shares, train, test = args
    chosen = select(x[train], y[train], shares[train])
    model = fit(candidates()[chosen["winner"]], x[train], shares[train])
    order = [list(model.classes_).index(c) for c in CATEGORIES]
    return chosen["winner"], chosen["limits_met"], model.predict_proba(x[test])[:, order]


def replaces_v6(new: dict[str, float], old: dict[str, float]) -> bool:
    return (
        new["balanced_accuracy"] - old["balanced_accuracy"] >= MIN_GAIN
        and new["false_alarm_rate"] <= MAX_FALSE_ALARM_RATE
    )


def load_votes(ids: list[str]) -> tuple[list[str], np.ndarray]:
    refuse_half_b(ids)
    table = consensus_table(dev_annotation_rows(set(ids)))
    step = [table[i]["eval_step2"] for i in ids]
    votes = np.asarray([[s["votes"][c] for c in CATEGORIES] for s in step], dtype=float)
    return [str(s["consensus"]) for s in step], votes / votes.sum(axis=1, keepdims=True)


def _answers(folds: list[Any], parts: list[Any], n: int) -> np.ndarray:
    chance = np.empty((OUTER_REPEATS, n, 3))
    for k, ((_train, test), (_name, _met, part)) in enumerate(zip(folds, parts, strict=True)):
        chance[k // OUTER_SPLITS, test] = part
    return np.asarray(CATEGORIES, dtype=object)[chance.argmax(axis=2)]


def main() -> None:
    for path in (OUT, MODEL_OUT):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    ids = load_category_model()["training_record_ids"]
    labels, shares = load_votes(ids)
    y = np.asarray(labels)
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        values = list(pool.map(model_values, ids, chunksize=8))
        x = np.asarray([[row[name] for name in COLUMNS] for row in values])
        splitter = RepeatedStratifiedKFold(n_splits=OUTER_SPLITS, n_repeats=OUTER_REPEATS, random_state=SEED)
        folds = list(splitter.split(x, y))
        v6_parts = list(pool.map(outer_fold, [(x, y, tr, te) for tr, te in folds]))
        parts = list(pool.map(vote_fold, [(x, y, shares, tr, te) for tr, te in folds]))
    v6, new = _answers(folds, v6_parts, len(y)), _answers(folds, parts, len(y))
    old_scores, scores = summarize(v6, labels), summarize(new, labels)
    saved = json.loads(REPORT_PATH.read_text())["nested"]
    if any(saved[key] != value for key, value in old_scores.items()):
        raise ValueError("the v6 estimate does not reproduce")
    replace = replaces_v6(scores, old_scores)
    chosen = select(x, y, shares)
    report = {
        "disclaimer": "Research and education only — not medical advice.",
        "note": "Development result from nested cross-validation. Not a test result.",
        "vote_shares": {
            **scores,
            "recall": {c: float((new[:, y == c] == c).mean()) for c in CATEGORIES},
            "winners_in_outer_folds": dict(Counter(name for name, _met, _part in parts)),
            "by_group": {
                name: rates_mean(y[mask], new[:, mask])
                for name, mask in _groups(ids).items()
            },
        },
        "v6": old_scores,
        "vote_shares_minus_v6": paired(v6, new, labels),
        "replaces_v6": replace,
        "choice_on_all_records": chosen,
    }
    with OUT.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    if replace:
        final = fit(candidates()[chosen["winner"]], x, shares)
        medians = final.named_steps["impute"].statistics_.tolist()
        joblib.dump(
            {"pipeline": final, "columns": list(COLUMNS), "medians": medians, "winner": chosen["winner"],
             "training_record_ids": ids},
            MODEL_OUT,
        )
    keys = ("found_mean", "false_alarms_mean", "balanced_accuracy", "balanced_accuracy_ci95", "false_alarm_rate")
    print(json.dumps({"vote shares": {k: scores[k] for k in keys}, "v6": {k: old_scores[k] for k in keys}}, indent=1))
    print(json.dumps({k: report[k] for k in ("vote_shares_minus_v6", "replaces_v6", "choice_on_all_records")}, indent=1))
    print(report["vote_shares"]["recall"], report["vote_shares"]["winners_in_outer_folds"], report["vote_shares"]["by_group"])


def _groups(ids: list[str]) -> dict[str, np.ndarray]:
    dev = (RESULTS.parent / "splits" / "dev_record_ids.txt").read_text().split()
    mask = np.isin(ids, dev)
    return {"dev": mask, "half_a": ~mask}


if __name__ == "__main__":
    main()
