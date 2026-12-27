"""Hand-calculated checks for the v4 development scorer."""

from __future__ import annotations

from pathlib import Path

import pytest

from evals.human_benchmark import leave_one_out_pairs
from evals.metrics import bootstrap_balanced_accuracy_ci, score_label_pair, score_with_failures
from evals.score_v4_dev import check_rows, floor_effect, protocol_floor, write_new

N, S, P = "normal", "suspicious", "pathological"


def test_failure_counts_as_a_miss_for_its_class() -> None:
    truth = [N, N, S, S, P]
    pred = [N, S, S, None, P]
    scored = score_with_failures(truth, pred, "model_only")
    # Recalls: N 1/2, S 1/2, P 1/1.
    assert scored["model_only_recall"] == {N: 0.5, S: 0.5, P: 1.0}
    assert scored["model_only_balanced_accuracy"] == pytest.approx(2.0 / 3.0)
    # Precision ignores the failure: S is right in 1 of 2 predictions.
    assert scored["model_only_precision"] == {N: 1.0, S: 0.5, P: 1.0}
    assert scored["n"] == 5
    assert scored["n_failed"] == 1
    assert scored["model_only_pathological_false_alarm_rate"] == 0.0


def test_failure_scorer_equals_the_existing_scorer_without_failures() -> None:
    truth = [N, N, S, P, P, P, S, N]
    pred = [N, S, S, P, S, P, P, N]
    old = score_label_pair(truth, pred, "after_floor")
    new = score_with_failures(truth, pred, "after_floor")
    for key in (
        "after_floor_balanced_accuracy",
        "after_floor_recall",
        "after_floor_precision",
        "after_floor_pathological_recall",
        "after_floor_pathological_false_alarm_rate",
    ):
        assert new[key] == pytest.approx(old[key])
    low, high = bootstrap_balanced_accuracy_ci(truth, pred)
    assert new["after_floor_balanced_accuracy_ci95"] == pytest.approx([low, high])


def test_protocol_floor_raises_never_lowers_and_ignores_undetermined() -> None:
    assert protocol_floor(N, S) == S
    assert protocol_floor(P, N) == P
    assert protocol_floor(N, "undetermined") == N
    assert protocol_floor(None, P) is None


def test_floor_effect_classifies_helped_hurt_and_still_wrong() -> None:
    ids = ["a", "b", "c", "d", "e"]
    truth = [S, N, P, N, S]
    before = [N, N, N, N, None]
    after = [S, S, S, N, None]
    effect = floor_effect(ids, truth, before, after)
    assert effect["n_changed"] == 3
    assert [row["record_id"] for row in effect["helped"]] == ["a"]
    assert [row["record_id"] for row in effect["hurt"]] == ["b"]
    assert [row["record_id"] for row in effect["still_wrong"]] == ["c"]
    assert effect["net_correct_change"] == 0


def _row(record_id: str, label: str = S) -> dict[str, object]:
    return {"record_id": record_id, "case_id": f"case-{record_id}", "consensus_step2": label}


def test_check_rows_refuses_test_records_and_mismatches() -> None:
    test_id = Path("evals/splits/test_record_ids.txt").read_text().split()[0]
    with pytest.raises(SystemExit, match="locked test"):
        check_rows([_row(test_id)], {test_id: S})
    check_rows([_row("1004")], {"1004": S})
    with pytest.raises(ValueError, match="consensus"):
        check_rows([_row("1004", N)], {"1004": S})
    with pytest.raises(ValueError, match="eligible"):
        check_rows([_row("1004")], {"1004": S, "1008": S})
    with pytest.raises(ValueError, match="duplicate"):
        check_rows([_row("1004"), _row("1004")], {"1004": S})


def test_existing_output_is_not_overwritten(tmp_path: Path) -> None:
    out = tmp_path / "score.json"
    write_new({out: "first"})
    with pytest.raises(FileExistsError):
        write_new({tmp_path / "other.md": "x", out: "second"})
    assert out.read_text() == "first"
    assert not (tmp_path / "other.md").exists()


def test_leave_one_out_pairs_use_only_the_other_experts() -> None:
    rows = [
        {"rec_id": "r", "expert_id": expert, "eval_step2": code}
        for expert, code in (("1", "1"), ("2", "2"), ("3", "2"))
    ]
    pairs = leave_one_out_pairs(rows, ["r"])
    # Expert 1 sees S,S. Experts 2 and 3 each see a tie, so they are not scored.
    assert pairs == {"1": [("r", S, N)]}
