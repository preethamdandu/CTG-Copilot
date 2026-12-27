"""Score the saved v4 inputs-4 development run under evals/PROTOCOL.md.

Research and education only — not medical advice. No model is called.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from agent.run import reference_for_record
from agent.safety import apply_safety_floor
from ctg.annotations import annotation_path, load_annotations
from ctg.config import load_config, repo_root
from ctg.features import PROLONGED_SECONDS_INPUTS4, reference2_summary
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from evals.human_benchmark import expert_benchmark, leave_one_out_pairs
from evals.metrics import score_label_pair, score_with_failures
from evals.run_evals import refuse_locked_test_ids
from evals.score_baselines import eligible_dev

CLASSES = ("normal", "suspicious", "pathological")
RUN_NAME = "2026-12-26_v4_inputs4_dev_nvidia-nemotron-3.5-super-vl-120b-a12b.json"
FAILURE_CAUSE = {
    # The two record ids are not in the public copy.
    "failed-1": "Cancelled while waiting on the provider. Consistent with the 420 s assessment "
    "timeout, but elapsed time was not saved, so the cause is not proven.",
    "failed-2": "Our bug, before any model call. preflight_record replaced the record id inside "
    "the digits of variability_bpm and broke the JSON.",
}


def check_rows(rows: list[dict[str, Any]], eligible: dict[str, str]) -> None:
    """Stop unless the rows are exactly the eligible development records."""
    refuse_locked_test_ids(rows, unlock_test=False)
    ids = [str(row["record_id"]) for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate record in the run")
    if set(ids) != set(eligible):
        raise ValueError("run records are not the eligible development records")
    for row in rows:
        if row["consensus_step2"] != eligible[str(row["record_id"])]:
            raise ValueError(f"saved consensus differs for {row['record_id']}")


def protocol_floor(model_category: str | None, reference2: str) -> str | None:
    """Apply the protocol floor. A failed row stays failed."""
    if model_category is None or reference2 == "undetermined":
        return model_category
    return apply_safety_floor(model_category, reference2)[0]


def floor_effect(
    ids: list[str],
    truth: list[str],
    before: list[str | None],
    after: list[str | None],
) -> dict[str, Any]:
    """Sort every changed row into helped, hurt, or still wrong."""
    groups: dict[str, list[dict[str, Any]]] = {"helped": [], "hurt": [], "still_wrong": []}
    for record_id, label, old, new in zip(ids, truth, before, after, strict=True):
        if old == new:
            continue
        name = "helped" if new == label else "hurt" if old == label else "still_wrong"
        groups[name].append(
            {"record_id": record_id, "consensus": label, "model": old, "after_floor": new}
        )
    return {
        "n_changed": sum(len(group) for group in groups.values()),
        "net_correct_change": len(groups["helped"]) - len(groups["hurt"]),
        "by_consensus": {
            label: {name: sum(r["consensus"] == label for r in group) for name, group in groups.items()}
            for label in CLASSES
        },
        **groups,
    }


def write_new(files: dict[Path, str]) -> None:
    """Write new files. Write nothing if any of them exists."""
    for path in files:
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    for path, text in files.items():
        with path.open("x") as handle:
            handle.write(text)


def _reference2(record_id: str) -> str:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    summary = reference2_summary(
        record.fhr,
        record.uc,
        record.fs,
        end=stage_two_end_sample(record.metadata, int(record.fhr.size)),
        prolonged_seconds=PROLONGED_SECONDS_INPUTS4,
    )
    return str(summary["figo_category_reference2"])


def _named(scores: dict[str, Any], name: str) -> dict[str, Any]:
    return {key.replace("model_only_", f"{name}_"): value for key, value in scores.items()}


def _pair(truth: list[str], pred: list[str | None], prefix: str) -> dict[str, Any]:
    """Headline on every record, plus the completed-only metrics."""
    done = [(t, p) for t, p in zip(truth, pred, strict=True) if p is not None]
    completed = score_label_pair([t for t, _ in done], [str(p) for _, p in done], prefix)
    return {
        "all_eligible": score_with_failures(truth, pred, prefix),
        "completed_only": {"n": len(done), **completed},
    }


def _require_equal(name: str, new: Any, saved: Any) -> None:
    if new != saved:
        raise ValueError(f"recomputed {name} differs from the saved result")


def build_report() -> dict[str, Any]:
    results = repo_root() / "evals" / "results"
    rows = json.loads((results / RUN_NAME).read_text())["cases"]
    eligible = dict(eligible_dev())
    check_rows(rows, eligible)
    ids = [str(row["record_id"]) for row in rows]
    truth = [eligible[i] for i in ids]
    model = [row["model_category"] if row["schema_valid"] else None for row in rows]
    as_run = [row["final_category"] if row["schema_valid"] else None for row in rows]
    ref2 = [_reference2(i) for i in ids]
    floor = [protocol_floor(m, r) for m, r in zip(model, ref2, strict=True)]
    for record_id, before, saved in zip(ids, model, as_run, strict=True):
        if before is not None:
            again = apply_safety_floor(before, reference_for_record(record_id))[0]
            _require_equal(f"as-run floor for {record_id}", again, saved)

    # Baselines must reproduce the saved file.
    saved = json.loads((results / "baselines_dev_inputs4.json").read_text())
    majority = Counter(truth).most_common(1)[0][0]
    majority_scores = _named(score_label_pair(truth, [majority] * len(truth), "model_only"), "majority")
    _require_equal("majority class", (majority, majority_scores), (saved["majority_class"], saved["majority"]))
    # The saved bootstrap used split-file order.
    order = {record_id: k for k, record_id in enumerate(eligible)}
    determined = sorted((k for k, r in enumerate(ref2) if r != "undetermined"), key=lambda k: order[ids[k]])
    ref2_scores = _named(
        score_label_pair([truth[k] for k in determined], [ref2[k] for k in determined], "model_only"),
        "reference2",
    )
    _require_equal("reference-2", ref2_scores, saved["reference2"])

    # Same records for every row of the table.
    common = [k for k in determined if model[k] is not None]
    common_truth = [truth[k] for k in common]

    def on_common(pred: list[str | None], prefix: str) -> dict[str, Any]:
        return score_label_pair(common_truth, [str(pred[k]) for k in common], prefix)

    # Humans, then the model on each expert's own leave-one-out labels.
    human = expert_benchmark(list(eligible))
    _require_equal("human benchmark", human, json.loads((results / "human_benchmark_dev.json").read_text()))
    raw = repo_root() / load_config()["data"]["raw_dir"]
    pairs = leave_one_out_pairs(load_annotations(annotation_path(raw)), list(eligible))

    def leave_one_out(pred: list[str | None], prefix: str) -> dict[str, Any]:
        by_id = dict(zip(ids, pred, strict=True))
        scores = [
            score_with_failures([t for _, t, _ in items], [by_id[i] for i, _, _ in items], prefix, n_bootstrap=1)
            for _expert, items in sorted(pairs.items(), key=lambda item: int(item[0]))
        ]
        accuracy = [s[f"{prefix}_balanced_accuracy"] for s in scores]
        recall = [s[f"{prefix}_pathological_recall"] for s in scores]
        return {
            f"{prefix}_balanced_accuracy_median": median(accuracy),
            f"{prefix}_balanced_accuracy_min": min(accuracy),
            f"{prefix}_balanced_accuracy_max": max(accuracy),
            f"{prefix}_pathological_recall_median": median(recall),
            "n_experts_model_scored_higher": sum(
                a > e["balanced_accuracy"] for a, e in zip(accuracy, human["experts"], strict=True)
            ),
            "n_experts": len(accuracy),
        }

    return {
        "run_file": RUN_NAME,
        "prompt_version": "v4",
        "input_version": "inputs-4",
        "label": "step-2 expert consensus",
        "n_eligible_dev": len(ids),
        "n_completed": sum(m is not None for m in model),
        "majority_class": majority,
        "majority": {"n": len(ids), **majority_scores},
        "reference2": {"n": len(determined), "n_undetermined": len(ids) - len(determined), **ref2_scores},
        "v4_model_only": _pair(truth, model, "model_only"),
        "v4_after_floor": _pair(truth, floor, "after_floor"),
        "v4_after_floor_as_run_not_protocol": _pair(truth, as_run, "after_floor"),
        "same_records": {
            "n": len(common),
            "majority": _named(
                score_label_pair(common_truth, [majority] * len(common), "model_only"), "majority"
            ),
            "reference2": _named(on_common(ref2, "model_only"), "reference2"),
            "v4_model_only": on_common(model, "model_only"),
            "v4_after_floor": on_common(floor, "after_floor"),
        },
        "human_leave_one_out": {
            **{key: human[key] for key in human if key.startswith(("balanced", "pathological"))},
            "v4_model_only": leave_one_out(model, "model_only"),
            "v4_after_floor": leave_one_out(floor, "after_floor"),
        },
        "failures": [
            {
                "record_id": row["record_id"],
                "consensus": row["consensus_step2"],
                "error_type": row["error_type"],
                "error": row["error"],
                "cause": FAILURE_CAUSE[row["record_id"]],
            }
            for row in rows
            if not row["schema_valid"]
        ],
        "floor_protocol": floor_effect(ids, truth, model, floor),
        "floor_as_run_not_protocol": floor_effect(ids, truth, model, as_run),
    }


def _metric(scores: dict[str, Any], suffix: str) -> Any:
    return next((v for k, v in scores.items() if k == suffix or k.endswith("_" + suffix)), None)


def _line(name: str, scores: dict[str, Any], n: int, kappa: float | None = None) -> str:
    low, high = _metric(scores, "balanced_accuracy_ci95")
    kappa = _metric(scores, "quadratic_weighted_kappa") if kappa is None else kappa
    recall = next(v for k, v in scores.items() if k.endswith("_recall") and isinstance(v, dict))
    precision = _metric(scores, "precision")
    return (
        f"| {name} | {n} | {_metric(scores, 'balanced_accuracy'):.3f} | {low:.3f} to {high:.3f} | {kappa:.3f} | "
        + " / ".join(f"{recall[c]:.3f}" for c in CLASSES)
        + " | "
        + " / ".join(f"{precision[c]:.3f}" for c in CLASSES)
        + f" | {_metric(scores, 'pathological_false_alarm_rate'):.3f} |"
    )


HEADER = [
    "| Predictor | n | Balanced accuracy | 95% CI | Weighted kappa | Recall N / S / P | Precision N / S / P | Pathological false alarms |",
    "| --- | --- | --- | --- | --- | --- | --- | --- |",
]


def markdown(report: dict[str, Any]) -> str:
    """Render the saved report. Every number comes from ``report``."""
    v4 = (
        ("v4 model-only", "v4_model_only"),
        ("v4 after-floor", "v4_after_floor"),
        ("v4 after-floor, as-run, not protocol", "v4_after_floor_as_run_not_protocol"),
    )
    n, done = report["n_eligible_dev"], report["n_completed"]
    out = [
        "# v4 inputs-4 development run, scored on the step-2 expert consensus",
        "",
        "Research and education only — not medical advice. N = normal, S = suspicious, P = pathological.",
        "",
        f"## All {n} eligible records",
        "",
        f"A failed row is a miss. Kappa for v4 uses the {done} completed records. "
        f"Reference-2 excludes {report['reference2']['n_undetermined']} undetermined records.",
        "",
        *HEADER,
        _line(f"Majority class ({report['majority_class']})", report["majority"], report["majority"]["n"]),
        _line("Reference-2", report["reference2"], report["reference2"]["n"]),
    ]
    for name, key in v4:
        completed = report[key]["completed_only"]
        out.append(_line(name, report[key]["all_eligible"], n, _metric(completed, "quadratic_weighted_kappa")))
    out += ["", f"## The {done} completed records only", "", *HEADER]
    out += [_line(name, report[key]["completed_only"], done) for name, key in v4]
    same = report["same_records"]
    out += ["", f"## Same {same['n']} records for every row", "", "v4 completed and reference-2 determined.", "", *HEADER]
    for name, key in (("Majority class", "majority"), ("Reference-2", "reference2"), *v4[:2]):
        out.append(_line(name, same[key], same["n"]))
    out += ["", "## 3x3 counts", "", "Rows are consensus N, S, P. Columns are prediction N, S, P.", ""]
    tables = [("Majority class", report["majority"]), ("Reference-2", report["reference2"])]
    tables += [(name, report[key]["completed_only"]) for name, key in v4]
    out += ["| Predictor | Consensus N | Consensus S | Consensus P | Not in table |", "| --- | --- | --- | --- | --- |"]
    for name, scores in tables:
        cells = [" / ".join(map(str, line)) for line in _metric(scores, "confusion")]
        out.append(f"| {name} | {' | '.join(cells)} | {n - scores['n']} |")
    human = report["human_leave_one_out"]
    out += [
        "",
        "## Human benchmark, leave-one-out labels",
        "",
        "Each expert, and v4 on the same records, is scored against the consensus of the other experts. "
        "These labels differ from the consensus used above, so compare only within this table.",
        "",
        "| Predictor | Median balanced accuracy | Min to max | Median pathological recall | Experts v4 scored higher than |",
        "| --- | --- | --- | --- | --- |",
        f"| Experts | {human['balanced_accuracy_median']:.3f} | {human['balanced_accuracy_min']:.3f} to "
        f"{human['balanced_accuracy_max']:.3f} | {human['pathological_recall_median']:.3f} | |",
    ]
    for name, key, p in (
        ("v4 model-only", "v4_model_only", "model_only"),
        ("v4 after-floor", "v4_after_floor", "after_floor"),
    ):
        h = human[key]
        out.append(
            f"| {name} | {h[p + '_balanced_accuracy_median']:.3f} | {h[p + '_balanced_accuracy_min']:.3f} to "
            f"{h[p + '_balanced_accuracy_max']:.3f} | {h[p + '_pathological_recall_median']:.3f} | "
            f"{h['n_experts_model_scored_higher']} of {h['n_experts']} |"
        )
    out += ["", "## Failures", "", "| Record | Consensus | Error | Cause |", "| --- | --- | --- | --- |"]
    out += [f"| {f['record_id']} | {f['consensus']} | {f['error_type']} | {f['cause']} |" for f in report["failures"]]
    out += ["", "## Where the safety floor helped or hurt"]
    for title, key in (
        ("Protocol floor: reference-2, inputs-4 window", "floor_protocol"),
        ("As-run floor, not protocol: older reference, end-of-recording window", "floor_as_run_not_protocol"),
    ):
        effect = report[key]
        out += [
            "",
            f"### {title}",
            "",
            f"{effect['n_changed']} rows changed. Net change in correct rows: {effect['net_correct_change']:+d}.",
            "",
            "| Effect | N | S | P | Records |",
            "| --- | --- | --- | --- | --- |",
        ]
        for name in ("helped", "hurt", "still_wrong"):
            counts = " | ".join(str(effect["by_consensus"][c][name]) for c in CLASSES)
            listed = ", ".join(r["record_id"] for r in effect[name]) or "none"
            out.append(f"| {name.replace('_', ' ')} | {counts} | {listed} |")
    return "\n".join(out) + "\n"


def main() -> None:
    results = repo_root() / "evals" / "results"
    report = build_report()
    text = markdown(report)
    write_new(
        {
            results / "score_v4_inputs4_dev.json": json.dumps(report, indent=2) + "\n",
            results / "score_v4_inputs4_dev.md": text,
        }
    )
    print(text)


if __name__ == "__main__":
    main()
