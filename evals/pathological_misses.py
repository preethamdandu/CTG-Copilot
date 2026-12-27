"""Why are pathological records called suspicious? Plan: the last two addenda of evals/PROTOCOL.md.

Exploratory. Development records only, no model call. Annotation rows of other records
are dropped as the file is read. Models, folds and seed are those of evals/feature_ceiling.py.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
from sklearn.base import clone
from sklearn.model_selection import RepeatedStratifiedKFold

from ctg.annotations import annotation_path, consensus_table
from ctg.config import load_config, repo_root
from ctg.decel_features import NEW_FEATURE_NAMES, deceleration_features
from ctg.inputs5 import analysis_window
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from evals.feature_ceiling import CLASS_ORDER, FEATURE_NAMES, N_REPEATS, N_SPLITS, SEED, _as_float, _models
from evals.human_benchmark import leave_one_out_pairs
from evals.metrics import balanced_accuracy
from evals.score_dev_run import sent_results
from mcp_server.server import feature_payload

RISK = "probability_acidosis"
PRIMARY = "logistic_regression"
PATHOLOGICAL = "pathological"
EXPERT_MINUTES = 30.0
NOT_FAIR_IN_30 = ("reduced_variability_minutes", "increased_variability_minutes", "late_or_prolonged_span_minutes")
C_NAMES = tuple(name for name in FEATURE_NAMES if name not in NOT_FAIR_IN_30)
MIN_FOUND = 8.0
MAX_FALSE_ALARMS = 0.15 * 105
N_BOOTSTRAP = 2000


def record_features(record_id: str) -> dict[str, Any]:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    fs = record.fs
    full = feature_payload(record_id, record.fhr, record.uc, fs, input_version="inputs-5", metadata=record.metadata)
    # Cut first, so nothing before the experts' window can be used.
    start = max(0, end - int(round(EXPERT_MINUTES * 60.0 * fs)))
    short = feature_payload(
        record_id,
        record.fhr[start:end],
        record.uc[start:end],
        fs,
        input_version="inputs-5",
        metadata={"pos_ii_stage_sample": end - start},
    )
    window = analysis_window(record.fhr, record.uc, fs, end)
    return {
        "a": {name: full[name] for name in FEATURE_NAMES},
        "new": deceleration_features(record.fhr, record.uc, fs, end),
        "c": {name: short[name] for name in C_NAMES},
        "signal_loss_60min": float(np.mean(~np.isfinite(window.fhr))),
        "signal_loss_30min": float(np.mean(~np.isfinite(window.fhr[start - end :]))),
    }


def predict_by_repeat(model: Any, features: np.ndarray, labels: list[str]) -> np.ndarray:
    """One out-of-fold answer per record and repeat, shape (repeats, records)."""
    y = np.asarray(labels)
    splitter = RepeatedStratifiedKFold(n_splits=N_SPLITS, n_repeats=N_REPEATS, random_state=SEED)
    pred = np.empty((N_REPEATS, len(y)), dtype=object)
    for fold, (train, test) in enumerate(splitter.split(features, y)):
        pred[fold // N_SPLITS, test] = clone(model).fit(features[train], y[train]).predict(features[test])
    return pred


def _job(args: tuple[str, np.ndarray, list[str]]) -> np.ndarray:
    name, features, labels = args
    return predict_by_repeat(_models()[name], features, labels)


def _rates(pred: np.ndarray, truth: np.ndarray, index: np.ndarray) -> np.ndarray:
    """(balanced accuracy, pathological recall, false-alarm rate), averaged over repeats."""
    y = truth[index]
    right = (pred[:, index] == y).mean(axis=0)
    alarm = (pred[:, index] == PATHOLOGICAL).mean(axis=0)
    present = [name for name in CLASS_ORDER if name in truth]
    recalls = [right[y == name].mean() if (y == name).any() else 0.0 for name in present]
    return np.array([np.mean(recalls), recalls[-1], alarm[y != PATHOLOGICAL].mean()])


def resamples(n: int) -> list[np.ndarray]:
    rng = np.random.default_rng(SEED)
    return [rng.integers(0, n, size=n) for _ in range(N_BOOTSTRAP)]


def _interval(values: np.ndarray) -> list[float]:
    return [float(v) for v in np.percentile(values, [2.5, 97.5])]


KEYS = ("balanced_accuracy", "pathological_recall", "false_alarm_rate")


def summarize(pred: np.ndarray, labels: list[str]) -> dict[str, Any]:
    truth = np.asarray(labels)
    n_path = int((truth == PATHOLOGICAL).sum())
    is_path = truth == PATHOLOGICAL
    found = [int((row[is_path] == PATHOLOGICAL).sum()) for row in pred]
    alarms = [int((row[~is_path] == PATHOLOGICAL).sum()) for row in pred]
    everyone = np.arange(len(truth))
    point = _rates(pred, truth, everyone)
    boot = np.array([_rates(pred, truth, index) for index in resamples(len(truth))])
    per_repeat = [_rates(pred[[r]], truth, everyone)[0] for r in range(len(pred))]
    return {
        "n_records": len(truth),
        "n_pathological": n_path,
        "found_by_repeat": found,
        "false_alarms_by_repeat": alarms,
        "found_mean": sum(found) / len(found),
        "false_alarms_mean": sum(alarms) / len(alarms),
        "balanced_accuracy_range": [float(min(per_repeat)), float(max(per_repeat))],
        **{key: float(point[k]) for k, key in enumerate(KEYS)},
        **{f"{key}_ci95": _interval(boot[:, k]) for k, key in enumerate(KEYS)},
    }


def paired(first: np.ndarray, second: np.ndarray, labels: list[str]) -> dict[str, Any]:
    """``second`` minus ``first`` on the same resampled records."""
    truth = np.asarray(labels)
    everyone = np.arange(len(truth))
    point = _rates(second, truth, everyone) - _rates(first, truth, everyone)
    boot = np.array([_rates(second, truth, i) - _rates(first, truth, i) for i in resamples(len(truth))])
    return {key: {"difference": float(point[k]), "ci95": _interval(boot[:, k])} for k, key in enumerate(KEYS)}


def bar(found_by_repeat: list[int], alarms_by_repeat: list[int]) -> dict[str, Any]:
    """Apply the committed limits exactly. Borderline is within one record of either limit."""
    found = sum(found_by_repeat) / len(found_by_repeat)
    alarms = sum(alarms_by_repeat) / len(alarms_by_repeat)
    return {
        "meets_recall": found >= MIN_FOUND,
        "meets_false_alarms": alarms <= MAX_FALSE_ALARMS,
        "meets_bar": found >= MIN_FOUND and alarms <= MAX_FALSE_ALARMS,
        "borderline": abs(found - MIN_FOUND) <= 1.0 or abs(alarms - MAX_FALSE_ALARMS) <= 1.0,
    }


def decision(a_meets: bool, b_meets: bool) -> str:
    if a_meets:
        return "A meets the bar: propose one change to how the agent decides"
    if b_meets:
        return "only B meets the bar: propose adding the features"
    return "neither meets the bar: recommend stopping development and taking v4 to the locked test"


def dev_annotation_rows(wanted: set[str]) -> list[dict[str, str]]:
    path = annotation_path(repo_root() / load_config()["data"]["raw_dir"])
    with path.open(newline="") as handle:
        return [row for row in csv.DictReader(handle) if row["rec_id"] in wanted]


def expert_agreement(rows: list[dict[str, str]], ids: list[str]) -> list[dict[str, Any]]:
    out = []
    for expert_id, pairs in sorted(leave_one_out_pairs(rows, ids).items(), key=lambda item: int(item[0])):
        truth = [consensus for _id, consensus, _vote in pairs]
        vote = [own for _id, _consensus, own in pairs]
        path = [v == PATHOLOGICAL for t, v in zip(truth, vote, strict=True) if t == PATHOLOGICAL]
        other = [v == PATHOLOGICAL for t, v in zip(truth, vote, strict=True) if t != PATHOLOGICAL]
        out.append(
            {
                "expert": expert_id,
                "n": len(pairs),
                "balanced_accuracy": balanced_accuracy(truth, vote),
                "found": sum(path),
                "pathological": len(path),
                "false_alarms": sum(other),
                "non_pathological": len(other),
                "pathological_called": dict(Counter(v for t, v in zip(truth, vote, strict=True) if t == PATHOLOGICAL)),
            }
        )
    return out


def _check_sent(case: dict[str, Any], features: dict[str, Any], risk: Any) -> None:
    """The A values must be the ones the prompt received."""
    sent = sent_results(case, "compute_features")[0]
    if any(sent[name] != features[name] for name in FEATURE_NAMES):
        raise ValueError(f"{case['record_id']}: features differ from the saved run")
    if sent_results(case, "predict_risk")[0][RISK] != risk:
        raise ValueError(f"{case['record_id']}: risk score differs from the saved run")


def main() -> None:
    results = repo_root() / "evals" / "results"
    out = results / "pathological_misses_dev.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    splits = repo_root() / "evals" / "splits"
    dev = set((splits / "dev_record_ids.txt").read_text().split())
    runs = {
        v: {str(c["record_id"]): c for c in json.loads((results / f"{v}_inputs5_dev_run1.json").read_text())["cases"]}
        for v in ("v4", "v5")
    }
    ids = sorted(runs["v4"], key=int)
    if len(ids) != 125 or not set(ids) <= dev or set(ids) != set(runs["v5"]):
        raise ValueError("expected the 125 eligible development records")
    rows = dev_annotation_rows(set(ids))
    table = consensus_table(rows)
    labels = [str(table[i]["eval_step2"]["consensus"]) for i in ids]
    if labels != [runs["v4"][i]["consensus_step2"] for i in ids]:
        raise ValueError("consensus differs from the saved run")
    experts = expert_agreement(rows, ids)
    saved = json.loads((results / "human_benchmark_dev.json").read_text())["experts"]
    if [(e["expert"], e["n"], e["balanced_accuracy"]) for e in experts] != [
        (e["expert_id"], e["n"], e["balanced_accuracy"]) for e in saved
    ]:
        raise ValueError("expert scores differ from the saved benchmark")

    with ProcessPoolExecutor(max_workers=4) as pool:
        data = dict(zip(ids, pool.map(record_features, ids, chunksize=8), strict=True))
        risk = {i: sent_results(runs["v4"][i], "predict_risk")[0][RISK] for i in ids}
        for i in ids:
            for run in runs.values():
                _check_sent(run[i], data[i]["a"], risk[i])
        risk_column = np.asarray([_as_float(risk[i]) for i in ids])
        base = np.asarray([[_as_float(data[i]["a"][n]) for n in FEATURE_NAMES] for i in ids])
        new = np.asarray([[data[i]["new"][n] for n in NEW_FEATURE_NAMES] for i in ids])
        window30 = np.asarray([[_as_float(data[i]["c"][n]) for n in C_NAMES] for i in ids])
        sets = {
            "A": np.column_stack([base, risk_column]),
            "B": np.column_stack([base, risk_column, new]),
            "C": np.column_stack([window30, risk_column]),
        }
        keep = np.asarray([label != "normal" for label in labels])
        pair_labels = [label for label in labels if label != "normal"]
        jobs = {("all", s, m): (m, sets[s], labels) for s in "AB" for m in _models()}
        jobs[("all", "C", PRIMARY)] = (PRIMARY, sets["C"], labels)
        jobs |= {("pathological_vs_suspicious", s, m): (m, sets[s][keep], pair_labels) for s in "AB" for m in _models()}
        pred = dict(zip(jobs, pool.map(_job, jobs.values()), strict=True))

    models = [
        {"task": task, "inputs": s, "model": m, **summarize(p, labels if task == "all" else pair_labels)}
        for (task, s, m), p in pred.items()
    ]
    main_pred = {s: pred[("all", s, PRIMARY)] for s in "ABC"}
    bars = {
        row["inputs"]: bar(row["found_by_repeat"], row["false_alarms_by_repeat"])
        for row in models
        if row["task"] == "all" and row["model"] == PRIMARY
    }
    report = {
        "n_values": {s: int(m.shape[1]) for s, m in sets.items()},
        "left_out_of_C": list(NOT_FAIR_IN_30),
        "primary_model": PRIMARY,
        "experts": experts,
        "models": models,
        "paired": {
            "B_minus_A": paired(main_pred["A"], main_pred["B"], labels),
            "C_minus_A": paired(main_pred["A"], main_pred["C"], labels),
        },
        "bar": bars,
        "decision": decision(bars["A"]["meets_bar"], bars["B"]["meets_bar"]),
        "pathological_records": [
            {
                "record_id": i,
                "votes": table[i]["eval_step2"]["votes"],
                "v4": runs["v4"][i]["model_category"],
                "v5": runs["v5"][i]["model_category"],
                "out_of_fold": {s: dict(Counter(main_pred[s][:, k])) for s in "ABC"},
                "features": data[i]["a"],
                "risk": risk[i],
                "new_features": data[i]["new"],
                "signal_loss_60min": data[i]["signal_loss_60min"],
                "signal_loss_30min": data[i]["signal_loss_30min"],
            }
            for k, i in enumerate(ids)
            if labels[k] == PATHOLOGICAL
        ],
    }
    clean = json.loads(json.dumps(report), parse_constant=lambda _name: None)
    with out.open("x") as handle:
        handle.write(json.dumps(clean, indent=2) + "\n")
    for row in models:
        print(row["task"], row["inputs"], row["model"], row["found_mean"], row["false_alarms_mean"], round(row["balanced_accuracy"], 3))
    print(json.dumps({"bar": bars, "decision": report["decision"], "paired": report["paired"]}, indent=1))


if __name__ == "__main__":
    main()
