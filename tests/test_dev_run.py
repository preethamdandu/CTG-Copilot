"""The inputs-5 development runner and scorer, on small hand-calculated cases. No model is called."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from agent.run import CannotAssess
from ctg.signal_quality import SignalCheck
from evals import run_dev
from evals.score_dev_run import (
    changed_by_payload,
    exact_interval,
    paired_difference,
    predictions,
    score_run,
)

DEV = ["1004", "1007", "1008", "1009"]


def _setup(monkeypatch, tmp_path, outcomes):  # noqa: ANN001, ANN202
    calls = []

    async def assess(record_id, consensus, prompt):  # noqa: ANN001, ANN202
        calls.append(record_id)
        outcome = outcomes[record_id]
        if isinstance(outcome, Exception):
            raise outcome
        return {"schema_valid": True, "model_category": outcome, "record_id": record_id, "model_payload": []}

    monkeypatch.setattr(run_dev, "_assess", assess)
    monkeypatch.setattr(run_dev, "_consensus", lambda: {i: "normal" for i in outcomes})
    monkeypatch.setattr(run_dev, "RESULTS", tmp_path)
    monkeypatch.setattr(run_dev, "load_dotenv", lambda: None)
    return calls


def _run(**kwargs):  # noqa: ANN003, ANN202
    return asyncio.run(run_dev.run("v4", 1, **kwargs))


def test_the_first_rows_are_kept_when_the_run_continues(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    calls = _setup(monkeypatch, tmp_path, dict.fromkeys(DEV, "normal"))
    assert _run(limit=3) is None
    assert calls == DEV[:3]
    out = _run()
    assert calls == DEV
    saved = json.loads(out.read_text())
    assert [row["record_id"] for row in saved["cases"]] == DEV
    assert all(row["elapsed_seconds"] >= 0 and row["started_at_utc"] for row in saved["cases"])
    with pytest.raises(FileExistsError):
        _run()


def test_three_failures_in_a_row_stop_the_run(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    calls = _setup(monkeypatch, tmp_path, {i: RuntimeError("down") for i in DEV})
    with pytest.raises(RuntimeError, match="3 failures in a row"):
        _run()
    assert calls == DEV[:3]
    rows = [json.loads(line) for line in run_dev.checkpoint_path("v4", 1).read_text().splitlines()]
    assert [row["error"] for row in rows] == ["down"] * 3
    assert all("elapsed_seconds" in row for row in rows)


def test_five_failures_in_total_stop_the_run(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    """Never three in a row. Failures from before a resume count too."""
    ids = [f"made-up-{n}" for n in range(10)]
    outcomes = {i: "normal" if n % 2 else RuntimeError("down") for n, i in enumerate(ids)}
    monkeypatch.setattr(run_dev, "refuse_locked_test_ids", lambda rows, unlock_test: None)
    calls = _setup(monkeypatch, tmp_path, outcomes)
    assert _run(limit=3) is None
    with pytest.raises(RuntimeError, match="5 failures in total"):
        _run()
    assert calls == ids[:9]


def test_time_limits_are_raised_and_nothing_else() -> None:
    settings = run_dev.agent_settings()
    assert (settings["request_timeout_seconds"], settings["timeout_seconds"]) == (360, 1200)
    assert (settings["max_tokens"], settings["max_tool_calls"], settings["temperature"]) == (16384, 6, 0)
    assert (settings["enable_thinking"], settings["reasoning_effort"]) == (True, "low")
    assert settings["model"] == "nvidia/nemotron-3.5-super-vl-120b-a12b"


def test_cannot_assess_is_saved_and_is_not_a_failure(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    refusal = CannotAssess(SignalCheck(False, 12.0, 0.2))
    outcomes = {**{i: refusal for i in DEV[:3]}, DEV[3]: "normal"}
    _setup(monkeypatch, tmp_path, outcomes)
    rows = json.loads(_run().read_text())["cases"]
    assert [row["status"] for row in rows] == ["cannot_assess"] * 3 + ["completed"]
    assert rows[0]["valid_minutes"] == 12.0


def test_only_failures_are_rerun(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    refusal = CannotAssess(SignalCheck(False, 12.0, 0.2))
    outcomes = {DEV[0]: "pathological", DEV[1]: RuntimeError("x"), DEV[2]: refusal, DEV[3]: "normal"}
    calls = _setup(monkeypatch, tmp_path, outcomes)
    run_file = _run()
    before = run_file.read_bytes()
    calls.clear()
    asyncio.run(run_dev.rerun_failed("v4", 1))
    assert calls == [DEV[1]]
    assert run_file.read_bytes() == before


def test_a_locked_record_is_refused(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    calls = _setup(monkeypatch, tmp_path, {"1001": "normal"})
    with pytest.raises(SystemExit, match="locked"):
        _run()
    assert calls == []


def test_misses_and_false_alarms() -> None:
    """Recalls 1/2, 1/1, 1/2. One of three non-pathological records is called pathological."""
    truth = ["normal", "normal", "suspicious", "pathological", "pathological"]
    rows = [
        {"status": "completed", "model_category": "normal"},
        {"status": "completed", "model_category": "pathological"},
        {"status": "completed", "model_category": "suspicious"},
        {"status": "completed", "model_category": "pathological"},
        {"status": "cannot_assess", "model_category": None},
    ]
    scores = score_run(truth, predictions(rows), "model_only")
    headline = scores["all_eligible"]
    assert headline["model_only_balanced_accuracy"] == pytest.approx(2 / 3)
    assert headline["model_only_pathological_false_alarm_rate"] == pytest.approx(1 / 3)
    assert scores["counts"]["pathological"] == {
        "n": 2, "normal": 0, "suspicious": 0, "pathological": 1, "no_answer": 1,
    }
    assert scores["assessed_only"]["n"] == 4


def test_exact_interval() -> None:
    low, high = exact_interval(8, 20)
    assert (low, high) == (pytest.approx(0.1912, abs=1e-4), pytest.approx(0.6395, abs=1e-4))
    assert exact_interval(0, 20)[0] == 0.0
    assert exact_interval(20, 20)[1] == 1.0


def test_paired_difference() -> None:
    truth = ["normal", "suspicious", "pathological"] * 10
    same = paired_difference(truth, list(truth), list(truth))
    assert (same["difference"], same["ci95"]) == (0.0, [0.0, 0.0])
    worse = [label if label != "pathological" else None for label in truth]
    assert paired_difference(truth, list(truth), worse)["difference"] == pytest.approx(1 / 3)
    assert paired_difference(truth, list(truth), worse)["ci95"][0] > 0


def test_changes_are_split_by_payload_and_class() -> None:
    rows = [
        SimpleNamespace(record_id="a", consensus="normal", old="normal", new="suspicious", same_payload=True),
        SimpleNamespace(record_id="b", consensus="normal", old="normal", new="normal", same_payload=True),
        SimpleNamespace(record_id="c", consensus="pathological", old="normal", new="suspicious", same_payload=False),
        SimpleNamespace(record_id="d", consensus="normal", old=None, new="normal", same_payload=True),
    ]
    result = changed_by_payload(rows)
    assert result["identical_apart_from_risk"]["by_class"]["normal"] == {"n": 2, "changed": 1}
    assert result["features_changed"]["by_class"]["pathological"] == {"n": 1, "changed": 1}
    assert result["not_compared"] == ["d"]
