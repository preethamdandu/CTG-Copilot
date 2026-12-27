"""Score a saved inputs-5 development run under evals/PROTOCOL.md. No model is called.

    python -m evals.score_dev_run --prompt v4

Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
from typing import Any

import numpy as np
from scipy.stats import beta

from agent.case_ids import public_case_id, rewrite_ids
from agent.mcp_tools import sanitize_tool_result
from agent.run import reference_for_record
from ctg.config import load_config, repo_root
from ctg.load import load_record
from evals.compare_figo_field import compare_figo_field
from evals.evidence_check import check_evidence
from evals.metrics import balanced_accuracy, score_label_pair, score_with_failures
from evals.run_dev import rerun_path, result_path
from evals.score_baselines import eligible_dev
from evals.score_v4_dev import CLASSES, RUN_NAME, check_rows, floor_effect, protocol_floor, write_new
from mcp_server.server import _json_safe, feature_payload

CONTROL_PROMPT = "v4"


def predictions(rows: list[dict[str, Any]]) -> list[str | None]:
    """The model category, or None for a failure or ``cannot_assess``."""
    return [row["model_category"] if row["status"] == "completed" else None for row in rows]


def exact_interval(k: int, n: int) -> list[float]:
    """Clopper-Pearson 95% interval for k of n."""
    low = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    high = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return [low, high]


def score_run(truth: list[str], pred: list[str | None], prefix: str) -> dict[str, Any]:
    """Headline on every record, assessed records only, and the 3x3 counts with missing answers."""
    done = [(t, p) for t, p in zip(truth, pred, strict=True) if p is not None]
    counts = {}
    for label in CLASSES:
        row = Counter(p or "no_answer" for t, p in zip(truth, pred, strict=True) if t == label)
        counts[label] = {"n": truth.count(label), **{name: row[name] for name in (*CLASSES, "no_answer")}}
    false_alarms = sum(counts[label]["pathological"] for label in ("normal", "suspicious"))
    return {
        "all_eligible": score_with_failures(truth, pred, prefix),
        "assessed_only": {
            "n": len(done),
            **score_label_pair([t for t, _ in done], [str(p) for _, p in done], prefix),
        },
        "counts": counts,
        "recall_exact_ci95": {c: exact_interval(counts[c][c], counts[c]["n"]) for c in CLASSES if counts[c]["n"]},
        "false_alarms": [false_alarms, sum(label != "pathological" for label in truth)],
    }


def paired_difference(
    truth: list[str], new: list[str | None], old: list[str | None], n_bootstrap: int = 2000, seed: int = 0
) -> dict[str, Any]:
    """Balanced accuracy of ``new`` minus ``old``, with a paired bootstrap 95% interval."""
    classes = np.asarray([CLASSES.index(label) for label in truth])
    delta = np.asarray(
        [int(a == t) - int(b == t) for t, a, b in zip(truth, new, old, strict=True)], dtype=float
    )

    def difference(index: np.ndarray) -> float:
        n = np.bincount(classes[index], minlength=3)
        total = np.bincount(classes[index], weights=delta[index], minlength=3)
        return float(np.divide(total, n, out=np.zeros(3), where=n > 0).mean())

    rng = np.random.default_rng(seed)
    draws = [difference(rng.integers(0, classes.size, size=classes.size)) for _ in range(n_bootstrap)]
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"difference": difference(np.arange(classes.size)), "ci95": [float(low), float(high)]}


def sent_results(row: dict[str, Any], tool: str) -> list[dict[str, Any]]:
    """The successful results of one tool in a saved conversation, as the model saw them."""
    names: dict[str, str] = {}
    found = []
    for message in row["model_payload"]:
        if not isinstance(message["content"], list):
            continue
        for block in message["content"]:
            if block.get("type") == "tool_use":
                names[block["id"]] = block["name"]
            elif block.get("type") == "tool_result" and names.get(block["tool_use_id"]) == tool:
                body = json.loads(block["content"])
                if body.get("ok") is True:
                    found.append(body)
    return found


def _feature_result(record_id: str, version: str) -> dict[str, Any] | None:
    """The compute_features result the model would see, or None for a tool error."""
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        payload = feature_payload(
            record_id, record.fhr, record.uc, record.fs, input_version=version, metadata=record.metadata
        )
    except ValueError:
        return None
    cleaned = sanitize_tool_result("compute_features", {"ok": True, **_json_safe(payload)})
    cleaned = rewrite_ids(cleaned, {record_id: public_case_id(record_id)})
    return {key: value for key, value in cleaned.items() if key != "disclaimer"}


def _feature_pair(record_id: str) -> tuple[Any, Any, str]:
    return (
        _feature_result(record_id, "inputs-4"),
        _feature_result(record_id, "inputs-5"),
        reference_for_record(record_id, input_version="inputs-5"),
    )


def _check_sent(record_id: str, row: dict[str, Any], expected: dict[str, Any] | None) -> None:
    for body in sent_results(row, "compute_features"):
        body.pop("disclaimer", None)
        if body != expected:
            raise ValueError(f"the saved features of {record_id} are not the rebuilt ones")


def changed_by_payload(rows: list[SimpleNamespace]) -> dict[str, Any]:
    """Count category changes, split by whether the features stayed identical."""
    result: dict[str, Any] = {
        "not_compared": [r.record_id for r in rows if r.old is None or r.new is None]
    }
    both = [r for r in rows if r.old is not None and r.new is not None]
    for name, same in (("identical_apart_from_risk", True), ("features_changed", False)):
        group = [r for r in both if r.same_payload is same]
        moved = [r for r in group if r.old != r.new]
        result[name] = {
            "n": len(group),
            "changed": len(moved),
            "by_class": {
                label: {
                    "n": sum(r.consensus == label for r in group),
                    "changed": sum(r.consensus == label for r in moved),
                }
                for label in CLASSES
            },
            "became_correct": sum(r.new == r.consensus for r in moved),
            "became_wrong": sum(r.old == r.consensus for r in moved),
            "changes": [
                {"record_id": r.record_id, "consensus": r.consensus, "old": r.old, "new": r.new} for r in moved
            ],
        }
    return result


def token_cap_cutoffs(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Requests that ended at the output-token cap. None when the run did not log requests."""
    if not all("requests" in row for row in rows):
        return None
    cut = {
        str(row["record_id"]): n
        for row in rows
        if (n := sum(request["finish_reason"] == "length" for request in row["requests"]))
    }
    failed = {str(row["record_id"]) for row in rows if row["status"] == "failed"}
    return {
        "n_requests": sum(cut.values()),
        "records_completed_anyway": [i for i in cut if i not in failed],
        "records_failed": [i for i in cut if i in failed],
    }


def success_rule(
    score: float, control: float, pathological: tuple[int, int], false_alarms: tuple[int, int]
) -> dict[str, Any]:
    """The committed v5 rule in evals/PROTOCOL.md. Needs 8 of 20 and at most 15% false alarms."""
    if pathological[1] != 20 or false_alarms[1] != 105:
        raise ValueError("the rule is defined on 20 pathological and 105 other records")
    conditions = {
        "balanced_accuracy_above_control": score > control,
        "pathological_recall_at_least_8_of_20": pathological[0] >= 8,
        "false_alarms_at_most_15_percent_of_105": false_alarms[0] * 100 <= 15 * false_alarms[1],
    }
    return {"conditions": conditions, "passed": all(conditions.values())}


def compare_with_control(
    ids: list[str], truth: list[str], pred: list[str | None], refs: list[str], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """The v5 comparisons fixed in the protocol, against the v4 control run on inputs-5."""
    saved = json.loads(result_path(CONTROL_PROMPT, 1).read_text())["cases"]
    check_rows(saved, dict(zip(ids, truth, strict=True)))
    by_id = {str(row["record_id"]): row for row in saved}
    control = predictions([by_id[i] for i in ids])
    model = score_run(truth, pred, "model_only")
    base = score_run(truth, control, "model_only")
    key = "model_only_balanced_accuracy"
    counts = model["counts"]["pathological"]
    strict = [
        (row["model_answer"]["strict_figo_result"], ref)
        for row, ref in zip(rows, refs, strict=True)
        if row["status"] == "completed"
    ]
    return {
        "control": result_path(CONTROL_PROMPT, 1).name,
        "control_model_only": base,
        "difference_from_control": paired_difference(truth, pred, control),
        "success_rule": success_rule(
            model["all_eligible"][key],
            base["all_eligible"][key],
            (counts["pathological"], counts["n"]),
            tuple(model["false_alarms"]),
        ),
        "strict_figo_vs_reference2": compare_figo_field(strict),
        "evidence_check": check_evidence(rows),
    }


def build_report(prompt: str, run_number: int) -> dict[str, Any]:
    results = repo_root() / "evals" / "results"
    saved = json.loads(result_path(prompt, run_number).read_text())
    rows = saved["cases"]
    eligible = dict(eligible_dev())
    check_rows(rows, eligible)
    ids = [str(row["record_id"]) for row in rows]
    truth = [eligible[i] for i in ids]
    pred = predictions(rows)
    original = {str(r["record_id"]): r for r in json.loads((results / RUN_NAME).read_text())["cases"]}
    old = [original[i]["model_category"] if original[i]["schema_valid"] else None for i in ids]
    with ProcessPoolExecutor(max_workers=4) as pool:
        pairs = list(pool.map(_feature_pair, ids, chunksize=8))
    for i, row, (before, after, _ref) in zip(ids, rows, pairs, strict=True):
        if original[i]["schema_valid"]:
            _check_sent(i, original[i], before)
        if row["status"] == "completed":
            _check_sent(i, row, after)
    floor = [protocol_floor(p, ref) for p, (_b, _a, ref) in zip(pred, pairs, strict=True)]
    compared = [
        SimpleNamespace(record_id=i, consensus=t, old=o, new=p, same_payload=before == after)
        for i, t, o, p, (before, after, _ref) in zip(ids, truth, old, pred, pairs, strict=True)
    ]
    model = score_run(truth, pred, "model_only")
    done = [(t, p) for t, p in zip(truth, pred, strict=True) if p is not None]
    if done and model["assessed_only"]["model_only_balanced_accuracy"] != balanced_accuracy(*map(list, zip(*done, strict=True))):
        raise ValueError("assessed-only score does not reproduce")
    rerun = rerun_path(prompt, run_number)
    elapsed = [float(row["elapsed_seconds"]) for row in rows]
    return {
        "disclaimer": "Research and education only — not medical advice.",
        "run": result_path(prompt, run_number).name,
        "prompt_version": prompt,
        "input_version": saved["input_version"],
        "settings": saved["settings"],
        "git_commits": sorted({row["git_commit"] for row in rows}),
        "status": dict(Counter(row["status"] for row in rows)),
        "cannot_assess": [i for i, row in zip(ids, rows, strict=True) if row["status"] == "cannot_assess"],
        "failures": [
            {k: row[k] for k in ("record_id", "consensus_step2", "error_type", "error", "elapsed_seconds")}
            for row in rows
            if row["status"] == "failed"
        ],
        "reruns": [
            {k: row.get(k) for k in ("record_id", "consensus_step2", "status", "model_category", "error", "elapsed_seconds")}
            for row in (json.loads(rerun.read_text())["cases"] if rerun.exists() else [])
        ],
        "token_cap_cutoffs": token_cap_cutoffs(rows),
        "elapsed_seconds": {
            "sum": round(sum(elapsed), 1),
            "median": float(np.median(elapsed)),
            "max": max(elapsed),
        },
        "model_only": model,
        "after_floor": score_run(truth, floor, "after_floor"),
        "floor_effect": floor_effect(ids, truth, pred, floor),
        "original_v4_inputs4": score_run(truth, old, "model_only"),
        "difference_from_original": paired_difference(truth, pred, old),
        "category_changes": changed_by_payload(compared),
        **(
            {}
            if prompt == CONTROL_PROMPT
            else compare_with_control(ids, truth, pred, [ref for _b, _a, ref in pairs], rows)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--run", type=int, default=1)
    args = parser.parse_args()
    report = build_report(args.prompt, args.run)
    out = result_path(args.prompt, args.run)
    write_new({out.with_name("score_" + out.name): json.dumps(report, indent=2) + "\n"})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
