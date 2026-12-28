"""Score the one locked run of v4 on half A, once.

    python -m evals.score_locked dev-test              # same code on the development run
    python -m evals.score_locked score --unlock-test   # the final score; never overwritten

Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import median
from typing import Any

import numpy as np

from agent.run import reference_for_record
from ctg.annotations import annotation_path, load_annotations
from ctg.config import load_config, repo_root
from evals.freeze import verify_freeze
from evals.human_benchmark import leave_one_out_pairs
from evals.metrics import balanced_accuracy
from evals.run_dev import RESULTS
from evals.run_locked import ELIGIBLE, STEM, check_ids, check_run, eligible_half_a
from evals.score_dev_run import exact_interval, paired_difference, predictions, score_run, token_cap_cutoffs
from evals.score_v4_dev import floor_effect, protocol_floor
from evals.secondary_model import combine, load_secondary, predict, record_values, sent_values
from evals.split_locked import SMOKE_TEST_ID

PATHOLOGICAL = "pathological"
OUT = RESULTS / f"score_{STEM}.json"


def score_systems(
    ids: list[str], truth: list[str], v4: list[str | None], alone: list[str | None]
) -> dict[str, Any]:
    secondary = combine(v4, alone)
    systems = {"v4": v4, "secondary": secondary, "set_a_alone": alone}
    keep = [k for k, i in enumerate(ids) if i != SMOKE_TEST_ID]
    return {
        **{name: score_run(truth, pred, "model_only") for name, pred in systems.items()},
        "secondary_minus_v4": paired_difference(truth, secondary, v4),
        "set_a_alone_minus_v4": paired_difference(truth, alone, v4),
        "without_1001": {
            name: score_run([truth[k] for k in keep], [pred[k] for k in keep], "model_only")
            for name, pred in systems.items()
        },
    }


def expert_scores(ids: list[str], systems: dict[str, list[str | None]]) -> dict[str, Any]:
    """Each expert against the others, and each system on the same leave-one-out labels."""
    rows = load_annotations(annotation_path(repo_root() / load_config()["data"]["raw_dir"]))
    pairs = leave_one_out_pairs(rows, ids)
    del rows

    def one(truth: list[str], pred: list[str | None]) -> dict[str, Any]:
        filled = [(t, p) for t, p in zip(truth, pred, strict=True)]
        path = [p == PATHOLOGICAL for t, p in filled if t == PATHOLOGICAL]
        other = [p == PATHOLOGICAL for t, p in filled if t != PATHOLOGICAL]
        recalls = [
            np.mean([p == label for t, p in filled if t == label]) if any(t == label for t, _ in filled) else 0.0
            for label in ("normal", "suspicious", PATHOLOGICAL)
        ]
        return {
            "n": len(filled),
            "balanced_accuracy": float(np.mean(recalls)),
            "found": [sum(path), len(path)],
            "false_alarms": [sum(other), len(other)],
        }

    experts, on_same = [], {name: [] for name in systems}
    for expert, items in sorted(pairs.items(), key=lambda item: int(item[0])):
        truth = [t for _i, t, _v in items]
        experts.append({"expert": expert, **one(truth, [v for _i, _t, v in items])})
        for name, pred in systems.items():
            by_id = dict(zip(ids, pred, strict=True))
            on_same[name].append(one(truth, [by_id[i] for i, _t, _v in items]))
    return {
        "experts": experts,
        "expert_median_balanced_accuracy": median(e["balanced_accuracy"] for e in experts),
        "system_median_on_the_same_labels": {
            name: median(s["balanced_accuracy"] for s in scores) for name, scores in on_same.items()
        },
    }


def build_report(rows: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    ids = [str(row["record_id"]) for row in rows]
    truth = [labels[i] for i in ids]
    v4 = predictions(rows)
    with ProcessPoolExecutor(max_workers=4) as pool:
        matrix = list(pool.map(record_values, ids, chunksize=8))
        refs = list(pool.map(reference_for_record, ids, chunksize=8))
    for row, again in zip(rows, matrix, strict=True):
        if row["status"] == "completed" and not np.array_equal(sent_values(row), again, equal_nan=True):
            raise ValueError(f"{row['record_id']}: the values v4 received are not the rebuilt ones")
    alone: list[str | None] = [
        None if row["status"] == "cannot_assess" else label
        for row, label in zip(rows, predict(load_secondary(), np.asarray(matrix)), strict=True)
    ]
    floor = [protocol_floor(p, ref) for p, ref in zip(v4, refs, strict=True)]
    if [row["final_category"] for row in rows] != floor:
        raise ValueError("the saved after-floor category does not reproduce")
    majority = Counter(truth).most_common(1)[0][0]
    judged = [k for k, ref in enumerate(refs) if ref != "undetermined"]
    seconds = [row["elapsed_seconds"] for row in rows if row["elapsed_seconds"] is not None]
    report = {
        "disclaimer": "Research and education only — not medical advice.",
        "n_eligible": len(ids),
        "class_counts": dict(Counter(truth)),
        "status": dict(Counter(row["status"] for row in rows)),
        "failures": [
            {"record_id": row["record_id"], "consensus": labels[str(row["record_id"])], "error_type": row["error_type"], "error": row["error"]}
            for row in rows
            if row["status"] == "failed"
        ],
        "cannot_assess": [row["record_id"] for row in rows if row["status"] == "cannot_assess"],
        "first_answer_not_valid": sum(row.get("first_attempt_schema_valid") is False for row in rows),
        "token_cap_cutoffs": token_cap_cutoffs(rows),
        "elapsed_seconds": {"sum": round(sum(seconds), 1), "median": median(seconds), "max": max(seconds)},
        **score_systems(ids, truth, v4, alone),
        "v4_after_floor": score_run(truth, floor, "after_floor"),
        "v4_floor_effect": floor_effect(ids, truth, v4, floor),
        "majority_class": {"class": majority, "balanced_accuracy": balanced_accuracy(truth, [majority] * len(truth))},
        "reference2": {
            "n_undetermined": len(ids) - len(judged),
            **score_run([truth[k] for k in judged], [refs[k] for k in judged], "model_only"),
            "undetermined_as_misses": score_run(truth, [None if r == "undetermined" else r for r in refs], "model_only"),
        },
        "human": expert_scores(ids, {"v4": v4, "secondary": combine(v4, alone), "set_a_alone": alone}),
    }
    for name in ("v4", "secondary", "set_a_alone"):
        k, n = report[name]["false_alarms"]
        report[name]["false_alarm_exact_ci95"] = exact_interval(k, n)
    return report


def dev_test() -> None:
    """The same code on the saved development run must reproduce v4's saved development scores."""
    rows = json.loads((RESULTS / "v4_inputs5_dev_run1.json").read_text())["cases"]
    report = build_report(rows, {str(row["record_id"]): row["consensus_step2"] for row in rows})
    saved = json.loads((RESULTS / "score_v4_inputs5_dev_run1.json").read_text())
    human = json.loads((RESULTS / "human_benchmark_dev.json").read_text())
    if report["v4"]["all_eligible"] != saved["model_only"]["all_eligible"]:
        raise ValueError("v4 scores do not reproduce")
    if report["v4_after_floor"] != saved["after_floor"]:
        raise ValueError("after-floor scores do not reproduce")
    if not np.allclose(
        [e["balanced_accuracy"] for e in report["human"]["experts"]], [e["balanced_accuracy"] for e in human["experts"]]
    ):
        raise ValueError("expert scores do not reproduce")
    print("development test passed: v4, after-floor and expert scores reproduce the saved files")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("action", choices=("dev-test", "score"))
    parser.add_argument("--unlock-test", action="store_true")
    args = parser.parse_args()
    if args.action == "dev-test":
        dev_test()
        return
    if OUT.exists():
        raise FileExistsError("half A has already been scored and is scored once")
    freeze = verify_freeze()
    saved = json.loads((RESULTS / f"{STEM}.json").read_text())
    if saved["freeze_sha256"] != freeze:
        raise ValueError("the run used another freeze")
    ids = ELIGIBLE.read_text().split()
    check_ids(ids, unlock_test=args.unlock_test)
    checks = check_run(saved["cases"], ids)
    labels = eligible_half_a()
    if list(labels) != ids:
        raise ValueError("the eligible records changed")
    report = {"freeze_sha256": freeze, "checks": checks, **build_report(saved["cases"], labels)}
    with OUT.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print("scored once and saved")


if __name__ == "__main__":
    main()
