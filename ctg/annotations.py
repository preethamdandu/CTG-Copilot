"""Expert CTU-UHB annotations. The raw CSV stays git-ignored."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ctg.sealed import HALF_B, annotation_reader, half_b_is_open

CLASS_NAME = {"1": "normal", "2": "suspicious", "3": "pathological"}
STEPS = ("eval_step1", "eval_step2", "eval_step3")
ANNOTATION_NAME = "ExpertAnnCTU-UHB-CTG_20150203.csv"


def annotation_path(raw_dir: Path) -> Path:
    """Return the ignored annotation CSV path under ``raw_dir``."""
    direct = raw_dir / ANNOTATION_NAME
    if direct.is_file():
        return direct
    nested = raw_dir.parent / ANNOTATION_NAME
    return nested if nested.is_file() else direct


def load_annotations(path: Path) -> list[dict[str, str]]:
    """Read the expert annotation CSV. Rows of sealed half B records are dropped."""
    with annotation_reader(), path.open(newline="") as handle:
        return [row for row in csv.DictReader(handle) if half_b_is_open() or row["rec_id"] not in HALF_B]


def expert_vote(labels: list[str]) -> str | None:
    """Collapse one expert's ratings for one record and step.

    Uninterpretable ratings are ignored. If the remaining ratings disagree,
    the expert has no vote.
    """
    usable = [CLASS_NAME[label] for label in labels if label in CLASS_NAME]
    if not usable:
        return None
    if len(set(usable)) != 1:
        return None
    return usable[0]


def plurality(votes: list[str]) -> tuple[str, dict[str, int]]:
    """Return the plurality class, or ``no consensus`` on a tie, plus the split."""
    split = {name: 0 for name in ("normal", "suspicious", "pathological")}
    for vote in votes:
        split[vote] += 1
    if not votes:
        return "no consensus", split
    top = max(split.values())
    winners = [name for name, count in split.items() if count == top]
    if len(winners) != 1:
        return "no consensus", split
    return winners[0], split


def consensus_table(rows: list[dict[str, str]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Build one consensus entry per record and step."""
    grouped: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for row in rows:
        for step in STEPS:
            grouped[(row["rec_id"], row["expert_id"], step)].append(row[step])
    by_record: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    records = sorted({row["rec_id"] for row in rows})
    experts_by_record: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        experts_by_record[row["rec_id"]].add(row["expert_id"])
    for record_id in records:
        for step in STEPS:
            votes = []
            for expert_id in sorted(experts_by_record[record_id], key=int):
                vote = expert_vote(grouped[(record_id, expert_id, step)])
                if vote is not None:
                    votes.append(vote)
            label, split = plurality(votes)
            by_record[record_id][step] = {
                "consensus": label,
                "votes": split,
                "n_votes": len(votes),
            }
    return dict(by_record)


def fleiss_kappa(vote_rows: list[list[str]]) -> float | None:
    """Fleiss' kappa for items that may have different numbers of raters."""
    usable = [votes for votes in vote_rows if len(votes) >= 2]
    if not usable:
        return None
    classes = ("normal", "suspicious", "pathological")
    agreements = []
    totals = Counter()
    n_ratings = 0
    for votes in usable:
        counts = Counter(votes)
        n_i = len(votes)
        agreements.append(
            sum(counts[name] * (counts[name] - 1) for name in classes) / (n_i * (n_i - 1))
        )
        totals.update(votes)
        n_ratings += n_i
    p_bar = sum(agreements) / len(agreements)
    p_e = sum((totals[name] / n_ratings) ** 2 for name in classes)
    if p_e == 1.0:
        return None
    return (p_bar - p_e) / (1.0 - p_e)


def expert_agreement(
    rows: list[dict[str, str]],
    step: str,
) -> dict[str, Any]:
    """Agreement of each expert vote with the consensus of the other experts."""
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    experts_by_record: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        grouped[(row["rec_id"], row["expert_id"])].append(row[step])
        experts_by_record[row["rec_id"]].add(row["expert_id"])
    scored = 0
    agreed = 0
    skipped = 0
    per_class = {
        name: {"n": 0, "agreed": 0} for name in ("normal", "suspicious", "pathological")
    }
    vote_rows: list[list[str]] = []
    for record_id, experts in experts_by_record.items():
        votes = {
            expert_id: expert_vote(grouped[(record_id, expert_id)])
            for expert_id in experts
        }
        usable = [vote for vote in votes.values() if vote is not None]
        vote_rows.append(usable)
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
                skipped += 1
                continue
            scored += 1
            per_class[vote]["n"] += 1
            if vote == consensus:
                agreed += 1
                per_class[vote]["agreed"] += 1
    return {
        "scored": scored,
        "agreed": agreed,
        "skipped_no_consensus": skipped,
        "agreement": None if scored == 0 else agreed / scored,
        "per_class": {
            name: {
                "n": values["n"],
                "agreed": values["agreed"],
                "agreement": None if values["n"] == 0 else values["agreed"] / values["n"],
            }
            for name, values in per_class.items()
        },
        "fleiss_kappa": fleiss_kappa(vote_rows),
        "fleiss_items": sum(1 for votes in vote_rows if len(votes) >= 2),
    }
