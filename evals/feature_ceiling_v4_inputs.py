"""Feature ceiling on every number v4 received on all completed records.

The saved ceiling used the 25 compute_features fields. v4 also received the
research acidosis probability on every completed record, so this adds it.
Models, settings, folds, and seed are the ones fixed in evals/feature_ceiling.py.
Development records only. No language model is called.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
from sklearn.base import clone
from sklearn.model_selection import RepeatedStratifiedKFold

from agent.mcp_tools import sanitize_tool_result
from ctg.config import repo_root
from evals.feature_ceiling import (
    FEATURE_NAMES,
    N_REPEATS,
    N_SPLITS,
    SEED,
    _fold_scores,
    _models,
    evaluate_model,
    load_dev_matrix,
)
from evals.run_evals import require_inputs4
from mcp_server.server import predict_risk

RISK = "probability_acidosis"


def pooled_by_repeat(model: Any, features: np.ndarray, labels: list[str]) -> dict[str, Any]:
    """Score all records together once per repeat, so n matches the v4 score."""
    y = np.asarray(labels)
    splitter = RepeatedStratifiedKFold(n_splits=N_SPLITS, n_repeats=N_REPEATS, random_state=SEED)
    pred = np.empty((N_REPEATS, len(y)), dtype=object)
    for fold, (train, test) in enumerate(splitter.split(features, y)):
        pred[fold // N_SPLITS, test] = clone(model).fit(features[train], y[train]).predict(features[test])
    scores = [_fold_scores(labels, row.tolist()) for row in pred]
    return {
        key: {
            "mean": float(np.mean([s[key] for s in scores])),
            "min": float(min(s[key] for s in scores)),
            "max": float(max(s[key] for s in scores)),
        }
        for key in scores[0]
    }


def _job(args: tuple[str, str, np.ndarray, list[str]]) -> dict[str, Any]:
    name, inputs, features, labels = args
    model = _models()[name]
    result = evaluate_model(name, clone(model), features, labels)
    result["inputs"] = inputs
    result["pooled_by_repeat"] = pooled_by_repeat(model, features, labels)
    return result


def main() -> None:
    require_inputs4()
    results = repo_root() / "evals" / "results"
    out = results / "feature_ceiling_dev_v4_inputs.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    ids, features, labels = load_dev_matrix()
    risk = [sanitize_tool_result("predict_risk", predict_risk(i))[RISK] for i in ids]
    with_risk = np.column_stack([features, np.asarray(risk, dtype=float)])
    jobs = [
        (name, inputs, matrix, labels)
        for inputs, matrix in (("features_25", features), ("features_25_plus_risk", with_risk))
        for name in _models()
    ]
    with ProcessPoolExecutor(max_workers=4) as pool:
        models = list(pool.map(_job, jobs))
    saved = json.loads((results / "feature_ceiling_dev_inputs4.json").read_text())["models"]
    for new, old in zip(models[:2], saved, strict=True):
        for key, value in old.items():
            if new[key] != value:
                raise ValueError(f"{old['model']} {key} does not reproduce the saved ceiling")
    report = {
        "n_eligible_dev": len(labels),
        "n_without_features": int(np.isnan(features).all(axis=1).sum()),
        "records_without_features": [i for i, row in zip(ids, features) if np.isnan(row).all()],
        "feature_names": [*FEATURE_NAMES, RISK],
        "note": "The risk score is out of fold for pH. It never used the expert labels, "
        "but it was fitted outside these folds.",
        "models": models,
    }
    with out.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print({k: v for k, v in report.items() if k not in {"models", "feature_names"}})
    for m in models:
        print(m["inputs"], m["model"], "fold mean", {k: round(m[k]["mean"], 3) for k in m["pooled_by_repeat"]})
        print("   pooled", {k: {a: round(b, 3) for a, b in v.items()} for k, v in m["pooled_by_repeat"].items()})


if __name__ == "__main__":
    main()
