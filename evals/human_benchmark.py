"""Leave-one-out expert benchmark on eligible development records."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ctg.annotations import annotation_path, expert_vote, load_annotations, plurality
from ctg.config import load_config, repo_root
from ctg.load import load_record
from evals.metrics import balanced_accuracy, class_recall


def _ids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text().splitlines() if line.strip()]


def eligible_dev_ids() -> list[str]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table_ids = []
    from ctg.annotations import consensus_table

    rows = load_annotations(annotation_path(raw))
    table = consensus_table(rows)
    for record_id in _ids(repo_root() / "evals" / "splits" / "dev_record_ids.txt"):
        record = load_record(raw / record_id)
        if record.metadata.get("pos_ii_stage_sample") == -1:
            continue
        if table[record_id]["eval_step2"]["consensus"] == "no consensus":
            continue
        table_ids.append(record_id)
    return table_ids


def leave_one_out_pairs(
    rows: list[dict[str, str]], record_ids: list[str]
) -> dict[str, list[tuple[str, str, str]]]:
    """Return (record id, consensus of the other experts, own vote) for each expert.

    An expert without a vote, and a tie among the others, are not scored.
    """
    wanted = set(record_ids)
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    experts_by_record: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row["rec_id"] not in wanted:
            continue
        grouped[(row["rec_id"], row["expert_id"])].append(row["eval_step2"])
        experts_by_record[row["rec_id"]].add(row["expert_id"])
    pairs: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for record_id in record_ids:
        votes = {
            expert_id: expert_vote(grouped[(record_id, expert_id)])
            for expert_id in experts_by_record[record_id]
        }
        for expert_id, vote in votes.items():
            if vote is None:
                continue
            others = [
                other
                for other_id, other in votes.items()
                if other_id != expert_id and other is not None
            ]
            consensus, _split = plurality(others)
            if consensus == "no consensus":
                continue
            pairs[expert_id].append((record_id, consensus, vote))
    return dict(pairs)


def expert_benchmark(record_ids: list[str]) -> dict[str, object]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    by_expert = leave_one_out_pairs(load_annotations(annotation_path(raw)), record_ids)
    grouped_by_vote = {"normal": 0, "suspicious": 0, "pathological": 0}
    grouped_by_consensus = {"normal": 0, "suspicious": 0, "pathological": 0}
    for pairs in by_expert.values():
        for _record_id, consensus, vote in pairs:
            grouped_by_vote[vote] += 1
            grouped_by_consensus[consensus] += 1
    experts = []
    for expert_id in sorted(by_expert, key=int):
        truth = [consensus for _record_id, consensus, _vote in by_expert[expert_id]]
        pred = [vote for _record_id, _consensus, vote in by_expert[expert_id]]
        recall = class_recall(truth, pred)
        experts.append(
            {
                "expert_id": expert_id,
                "n": len(truth),
                "balanced_accuracy": balanced_accuracy(truth, pred),
                "pathological_recall": recall["pathological"],
            }
        )
    accuracies = [row["balanced_accuracy"] for row in experts]
    recalls = [row["pathological_recall"] for row in experts]
    return {
        "n_eligible_dev": len(record_ids),
        "experts": experts,
        "balanced_accuracy_median": float(sorted(accuracies)[len(accuracies) // 2])
        if len(accuracies) % 2
        else float(sum(sorted(accuracies)[len(accuracies) // 2 - 1 : len(accuracies) // 2 + 1]) / 2),
        "balanced_accuracy_min": min(accuracies),
        "balanced_accuracy_max": max(accuracies),
        "pathological_recall_median": float(sorted(recalls)[len(recalls) // 2])
        if len(recalls) % 2
        else float(sum(sorted(recalls)[len(recalls) // 2 - 1 : len(recalls) // 2 + 1]) / 2),
        "pathological_recall_min": min(recalls),
        "pathological_recall_max": max(recalls),
        "earlier_per_class_grouping": "expert_vote",
        "grouped_by_vote": grouped_by_vote,
        "grouped_by_consensus": grouped_by_consensus,
    }


def main() -> None:
    report = expert_benchmark(eligible_dev_ids())
    out = repo_root() / "evals" / "results" / "human_benchmark_dev.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
