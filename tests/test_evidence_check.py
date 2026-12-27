"""The evidence check and the v5 success rule, on small hand-made rows. No model is called."""

from __future__ import annotations

import copy
import json

import pytest

from evals.evidence_check import check_evidence
from evals.score_dev_run import success_rule


def _row(items: list[tuple[str, object]], results: dict[str, dict[str, object]]) -> dict[str, object]:
    uses = [{"type": "tool_use", "id": name, "name": name, "input": {}} for name in results]
    replies = [
        {"type": "tool_result", "tool_use_id": name, "content": json.dumps({"ok": True, **body})}
        for name, body in results.items()
    ]
    evidence = [{"field": field, "value": value, "reason": "r"} for field, value in items]
    return {
        "record_id": "1004",
        "status": "completed",
        "model_category": "suspicious",
        "model_payload": [{"role": "assistant", "content": uses}, {"role": "user", "content": replies}],
        "model_answer": {
            "evidence": {
                "suspicious": {"for": evidence, "against": []},
                "pathological": {"for": [], "against": []},
            }
        },
    }


FEATURES = {
    "compute_features": {"baseline_bpm": 147.7198, "n_late": 0, "repetitive": False, "stv_ms": None, "share": 0.31},
    "get_record": {"metadata": {"gest_weeks": 40}},
}


@pytest.mark.parametrize(
    ("field", "value", "problem"),
    [
        ("baseline_bpm", 147.7198, None),
        ("baseline_bpm", 147.7, None),
        ("baseline_bpm", 148, None),
        ("baseline_bpm", "147.72", None),
        ("compute_features.baseline_bpm", 147.7, None),
        ("metadata.gest_weeks", 40, None),
        ("gest_weeks", 40, None),
        ("stv_ms", None, None),
        ("repetitive", False, None),
        ("baseline_bpm", 147.6, "value_differs"),
        ("baseline_bpm", 147, "value_differs"),
        ("share", 0, "value_differs"),
        ("n_late", False, "value_differs"),
        ("repetitive", 0, "value_differs"),
        ("stv_ms", 0, "value_differs"),
        ("n_late", None, "value_differs"),
        ("made_up", 1, "field_not_returned"),
    ],
)
def test_one_item(field: str, value: object, problem: str | None) -> None:
    result = check_evidence([_row([(field, value)], FEATURES)])
    assert result["n_items"] == 1
    assert [m["problem"] for m in result["mismatches"]] == ([problem] if problem else [])


def test_counts_and_rate_and_the_row_is_untouched() -> None:
    row = _row([("n_late", 0), ("baseline_bpm", 147.7), ("n_late", 3), ("nope", 1)], FEATURES)
    failed = {"record_id": "1007", "status": "failed", "model_category": None}
    before = copy.deepcopy([row, failed])
    result = check_evidence([row, failed])
    assert [row, failed] == before
    assert (result["n_records"], result["n_items"], result["n_mismatched"]) == (1, 4, 2)
    assert result["mismatch_rate"] == 0.5
    assert result["n_rounded"] == 1
    assert result["n_records_with_mismatch"] == 1


def test_no_items_has_no_rate() -> None:
    assert check_evidence([_row([], FEATURES)])["mismatch_rate"] is None


@pytest.mark.parametrize(
    ("score", "hits", "alarms", "passed"),
    [
        (0.51, 8, 15, True),
        (0.50, 8, 15, False),
        (0.51, 7, 15, False),
        (0.51, 8, 16, False),
    ],
)
def test_success_rule(score: float, hits: int, alarms: int, passed: bool) -> None:
    """15% of 105 is 15.75, so 15 false alarms pass and 16 do not."""
    result = success_rule(score, 0.50, (hits, 20), (alarms, 105))
    assert result["passed"] is passed
    assert len(result["conditions"]) == 3
