"""Score majority-class and reference-2 baselines on eligible dev records."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from ctg.features import PROLONGED_SECONDS_INPUTS4, reference2_summary
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from evals.metrics import score_label_pair


def _ids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text().splitlines() if line.strip()]


def eligible_dev() -> list[tuple[str, str]]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    rows = []
    for record_id in _ids(repo_root() / "evals" / "splits" / "dev_record_ids.txt"):
        record = load_record(raw / record_id)
        if record.metadata.get("pos_ii_stage_sample") == -1:
            continue
        label = table[record_id]["eval_step2"]["consensus"]
        if label == "no consensus":
            continue
        rows.append((record_id, label))
    return rows


def main() -> None:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    eligible = eligible_dev()
    labels = [label for _record_id, label in eligible]
    majority = Counter(labels).most_common(1)[0][0]
    majority_pred = [majority] * len(labels)
    ref_pred = []
    undetermined = 0
    scored_truth = []
    scored_pred = []
    for record_id, label in eligible:
        record = load_record(raw / record_id)
        end = stage_two_end_sample(record.metadata, int(record.fhr.size))
        summary = reference2_summary(
            record.fhr,
            record.uc,
            record.fs,
            end=end,
            prolonged_seconds=PROLONGED_SECONDS_INPUTS4,
        )
        category = str(summary["figo_category_reference2"])
        ref_pred.append(category)
        if category == "undetermined":
            undetermined += 1
            continue
        scored_truth.append(label)
        scored_pred.append(category)
    report = {
        "n_eligible_dev": len(eligible),
        "majority_class": majority,
        "majority": score_label_pair(labels, majority_pred, "model_only"),
        "reference2_undetermined": undetermined,
        "reference2_scored": len(scored_truth),
        "reference2": score_label_pair(scored_truth, scored_pred, "model_only"),
        "reference2_counts": dict(Counter(ref_pred)),
    }
    # Baselines are not model-only. Rename the prefix for the saved report.
    renamed = {}
    for key, value in report["majority"].items():
        renamed[key.replace("model_only_", "majority_")] = value
    report["majority"] = renamed
    renamed = {}
    for key, value in report["reference2"].items():
        renamed[key.replace("model_only_", "reference2_")] = value
    report["reference2"] = renamed
    out = repo_root() / "evals" / "results" / "baselines_dev_inputs4.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
