"""Score the one run of v7 on half B, once, as fixed in evals/HALF_B_PLAN.md. No AI call.

    python -m evals.score_half_b dev-test
    CTG_OPEN_SEALED_HALF_B=open-half-b python -m evals.score_half_b score

Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from agent.run import reference_for_record
from ctg.sealed import IDS_PATH, half_b_is_open
from evals.metrics import balanced_accuracy
from evals.run_half_b import RESULTS, RUN, check_rows, eligible, git, verify, write_new
from evals.score_dev_run import exact_interval, score_run
from evals.score_locked import expert_scores

OUT = RESULTS / "score_v7_half_b.json"
V4_SCORE = RESULTS / "score_v4_inputs5_locked_half_a.json"
CLASS_COUNTS = {"normal": 69, "suspicious": 86, "pathological": 16}
ESTIMATE = 0.591
ACCEPTED_FALSE_ALARMS = 0.15


def reading(accuracy_ci: list[float], false_alarm_ci: list[float]) -> dict[str, str]:
    """The words fixed in the plan before the result was known."""
    low, high = accuracy_ci
    if high < ESTIMATE:
        estimate = "the estimate was too optimistic"
    elif low > ESTIMATE:
        estimate = "the interval lies above the estimate"
    else:
        estimate = "the result agrees with the estimate"
    exceeded = false_alarm_ci[0] > ACCEPTED_FALSE_ALARMS
    return {
        "accuracy": estimate,
        "false_alarms": "the accepted rate was exceeded" if exceeded else "not shown to exceed the accepted rate",
    }


def doubt(rows: list[dict[str, Any]], truth: list[str]) -> dict[str, list[int]]:
    """[right, answered] with and without the doubt mark."""
    out = {}
    for name, mark in (("marked", True), ("not_marked", False)):
        right = [r["category"] == t for r, t in zip(rows, truth, strict=True) if r["category"] and r["doubtful"] is mark]
        out[name] = [sum(right), len(right)]
    return out


def build_report(rows: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    ids = [row["record_id"] for row in rows]
    truth = [labels[i] for i in ids]
    pred = [row["category"] for row in rows]
    with ProcessPoolExecutor(max_workers=4) as pool:
        refs = list(pool.map(reference_for_record, ids, chunksize=8))
    judged = [k for k, ref in enumerate(refs) if ref != "undetermined"]
    main = score_run(truth, pred, "model_only")
    main["false_alarm_exact_ci95"] = exact_interval(*main["false_alarms"])
    return {
        "disclaimer": "Research and education only — not medical advice.",
        "n_eligible": len(ids),
        "class_counts": dict(Counter(truth)),
        "status": dict(Counter(row["status"] for row in rows)),
        "v7": main,
        "reading": reading(main["all_eligible"]["model_only_balanced_accuracy_ci95"], main["false_alarm_exact_ci95"]),
        "pathological_called_normal": [i for i, t, p in zip(ids, truth, pred, strict=True) if (t, p) == ("pathological", "normal")],
        "doubt": doubt(rows, truth),
        "always_normal_balanced_accuracy": balanced_accuracy(truth, ["normal"] * len(truth)),
        "reference2": {
            "n_undetermined": len(ids) - len(judged),
            **score_run([truth[k] for k in judged], [refs[k] for k in judged], "model_only"),
            "undetermined_as_misses": score_run(truth, [None if r == "undetermined" else r for r in refs], "model_only"),
        },
        "human": expert_scores(ids, {"v7": pred}),
    }


def v4_half_a() -> dict[str, Any]:
    v4 = json.loads(V4_SCORE.read_text())["v4"]
    return {
        "note": "v4 on half A. These are different records, so this is not a paired comparison.",
        "balanced_accuracy": v4["all_eligible"]["model_only_balanced_accuracy"],
        "ci95": v4["all_eligible"]["model_only_balanced_accuracy_ci95"],
        "counts": v4["counts"],
        "false_alarms": v4["false_alarms"],
    }


def dev_test() -> None:
    """v4's saved half A answers, scored by this code, must give v4's published half A score."""
    if half_b_is_open():
        raise PermissionError("the development test runs with half B sealed")
    cases = json.loads((RESULTS / "v4_inputs5_locked_half_a.json").read_text())["cases"]
    rows = [
        {"record_id": str(c["record_id"]), "status": c["status"], "category": c["model_category"], "doubtful": False}
        for c in cases
    ]
    report = build_report(rows, eligible([row["record_id"] for row in rows]))
    saved = json.loads(V4_SCORE.read_text())
    same = {
        "v4": report["v7"] == saved["v4"],
        "class counts": report["class_counts"] == saved["class_counts"],
        "coded rules": report["reference2"] == saved["reference2"],
        "experts": report["human"]["experts"] == saved["human"]["experts"],
        "same labels": report["human"]["system_median_on_the_same_labels"]["v7"]
        == saved["human"]["system_median_on_the_same_labels"]["v4"],
    }
    if not all(same.values()):
        raise ValueError(f"the published half A scores do not reproduce: {same}")
    print("development test passed: the published half A scores reproduce exactly:", ", ".join(same))


def score() -> None:
    if OUT.exists():
        raise FileExistsError("half B has already been scored and is scored once")
    verify()
    if not git("ls-files", str(RUN)):
        raise ValueError("commit the run file before scoring")
    if not half_b_is_open():
        raise PermissionError("half B is sealed; see ctg/sealed.py")
    saved = json.loads(RUN.read_text())
    labels = eligible(Path(IDS_PATH).read_text().split())
    check_rows(saved["rows"], list(labels))
    if Counter(labels.values()) != Counter(CLASS_COUNTS):
        raise ValueError("the class counts are not those in the plan")
    report = build_report(saved["rows"], labels)
    write_new(OUT, {"freeze_sha256": saved["freeze_sha256"], "run_commit": saved["git_commit"], **report, "v4_half_a": v4_half_a()})
    print("scored once and saved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("action", choices=("dev-test", "score"))
    dev_test() if parser.parse_args().action == "dev-test" else score()
