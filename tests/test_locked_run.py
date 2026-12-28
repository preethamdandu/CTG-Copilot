"""The final locked run accepts only the frozen v4, and scoring treats missing answers as misses."""

import asyncio
import json
from pathlib import Path

import numpy as np
import pytest

from agent.case_ids import public_case_id
from ctg.config import repo_root
from tests.label_files import needs

ROOT = repo_root()


def _row(record_id: str, status: str = "completed", seconds: float = 50.0, error: str | None = None) -> dict:
    return {
        "record_id": record_id,
        "case_id": public_case_id(record_id),
        "status": status,
        "model_category": "normal" if status == "completed" else None,
        "elapsed_seconds": seconds,
        "error_type": error,
        "error": error,
    }


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from evals import run_locked

    monkeypatch.setattr(run_locked, "verify_freeze", lambda: "sha")
    monkeypatch.setattr(run_locked, "wait_for_provider", _no_wait)
    return run_locked


async def _no_wait(waited: float, sleep_first: bool = True) -> float:
    return waited + 300.0 if sleep_first else waited


def test_only_v4_with_its_own_settings_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent.run import agent_settings
    from evals import run_locked

    run_locked.check_settings(agent_settings())
    for change in ({"prompt_version": "v1"}, {"prompt_version": "v5"}, {"timeout_seconds": 1200}, {"temperature": 0.5}):
        with pytest.raises(run_locked.FreezeError):
            run_locked.check_settings({**agent_settings(), **change})


def test_a_changed_missing_or_extra_file_stops_the_run(tmp_path: Path) -> None:
    from evals.freeze import compare

    (tmp_path / "a.py").write_text("one")
    frozen = {"a.py": __import__("hashlib").sha256(b"one").hexdigest()}
    assert compare(frozen, ["a.py"], tmp_path) == []
    assert compare(frozen, ["a.py", "b.py"], tmp_path) == ["b.py: not in the freeze"]
    (tmp_path / "a.py").write_text("two")
    assert compare(frozen, ["a.py"], tmp_path) == ["a.py: changed"]
    (tmp_path / "a.py").unlink()
    assert compare(frozen, [], tmp_path) == ["a.py: missing"]


def test_half_b_and_unlisted_records_are_refused() -> None:
    from evals import run_locked

    half_b = (ROOT / "evals/splits/test_half_b_record_ids.txt").read_text().split()[0]
    half_a = (ROOT / "evals/splits/test_half_a_record_ids.txt").read_text().split()[0]
    with pytest.raises(PermissionError):
        run_locked.check_ids([half_b], unlock_test=True)
    with pytest.raises(SystemExit):
        run_locked.check_ids([half_a], unlock_test=False)
    with pytest.raises(ValueError):
        run_locked.check_ids(["1004"], unlock_test=True)
    run_locked.check_ids([half_a], unlock_test=True)


def test_resume_runs_only_records_never_attempted(runner, monkeypatch, tmp_path) -> None:
    files = runner.Files(tmp_path, "x")
    files.checkpoint.write_text(json.dumps(_row("1")) + "\n" + json.dumps(_row("2", "failed", error="E")) + "\n")
    # Record 3 was started and the program died before it was saved.
    files.attempts.write_text("".join(json.dumps({"record_id": i}) + "\n" for i in "123"))
    called = []

    async def one(record_id, consensus, prompt):
        assert consensus is None and prompt == "v4"
        called.append(record_id)
        return _row(record_id)

    monkeypatch.setattr(runner, "_one_row", one)
    rows = asyncio.run(runner.run_records(["1", "2", "3", "4"], files))
    assert called == ["4"]
    assert [r["status"] for r in rows] == ["completed", "failed", "failed", "completed"]
    assert rows[2]["error_type"] == "Interrupted"


def test_three_failures_wait_then_one_failure_waits_again(runner, monkeypatch, tmp_path) -> None:
    waits, status = [], iter(["failed"] * 4 + ["completed", "failed", "completed"])

    async def wait(waited, sleep_first=True):
        if sleep_first:
            waits.append(waited)
        return waited + 300.0 if sleep_first else waited

    async def one(record_id, consensus, prompt):
        s = next(status)
        return _row(record_id, s, error="ProviderError" if s == "failed" else None)

    monkeypatch.setattr(runner, "wait_for_provider", wait)
    monkeypatch.setattr(runner, "_one_row", one)
    rows = asyncio.run(runner.run_records([str(i) for i in range(7)], runner.Files(tmp_path, "x")))
    assert len(rows) == 7
    # After the 3rd failure, then again after the 4th with the wait still counting. A completion resets it.
    assert waits == [0.0, 300.0]


def test_a_leak_stops_at_once(runner, monkeypatch, tmp_path) -> None:
    async def one(record_id, consensus, prompt):
        return _row(record_id, "failed", error="PayloadLeak")

    monkeypatch.setattr(runner, "_one_row", one)
    with pytest.raises(runner.LeakError):
        asyncio.run(runner.run_records(["1", "2"], runner.Files(tmp_path, "x")))


def test_waiting_gives_up_after_three_hours(monkeypatch) -> None:
    from evals import run_locked

    async def never() -> float | None:
        return None

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(run_locked, "probe", never)
    monkeypatch.setattr(run_locked.asyncio, "sleep", no_sleep)
    with pytest.raises(run_locked.ProviderDown):
        asyncio.run(run_locked.wait_for_provider(0.0))


def test_secondary_rule() -> None:
    from evals.secondary_model import combine

    v4 = ["normal", "suspicious", "pathological", "pathological", None, "normal"]
    alone = ["pathological", "normal", "pathological", "suspicious", "pathological", None]
    # A missing v4 answer stays missing, whatever the model says.
    assert combine(v4, alone) == ["pathological", "suspicious", "pathological", "suspicious", None, None]


@needs("secondary_model_set_a.joblib")
def test_secondary_model_is_fitted_on_the_125_dev_records() -> None:
    from evals.secondary_model import COLUMNS, load_secondary, predict

    model = load_secondary()
    dev = set((ROOT / "evals/splits/dev_record_ids.txt").read_text().split())
    assert len(COLUMNS) == 26
    assert len(model["training_record_ids"]) == 125
    assert set(model["training_record_ids"]) <= dev
    assert model["pipeline"].named_steps["scale"].n_samples_seen_ == 125
    out = predict(model, np.full((2, 26), np.nan))
    assert len(out) == 2 and set(out) <= {"normal", "suspicious", "pathological"}


def test_scoring_counts_a_missing_answer_as_a_miss_and_reports_both_systems() -> None:
    from evals.score_locked import score_systems

    ids = ["1001", "a", "b", "c", "d"]
    truth = ["normal", "normal", "suspicious", "pathological", "pathological"]
    v4 = ["normal", None, "suspicious", "suspicious", "pathological"]
    alone = ["normal", "normal", "pathological", "pathological", "suspicious"]
    out = score_systems(ids, truth, v4, alone)
    assert out["v4"]["all_eligible"]["model_only_balanced_accuracy"] == pytest.approx((0.5 + 1 + 0.5) / 3)
    assert out["v4"]["counts"]["normal"]["no_answer"] == 1
    # secondary: normal, None, pathological, pathological, suspicious
    assert out["secondary"]["all_eligible"]["model_only_balanced_accuracy"] == pytest.approx((0.5 + 0 + 0.5) / 3)
    assert out["set_a_alone"]["all_eligible"]["model_only_balanced_accuracy"] == pytest.approx((1 + 0 + 0.5) / 3)
    assert out["secondary_minus_v4"]["difference"] == pytest.approx(-1 / 3)
    assert out["without_1001"]["v4"]["all_eligible"]["n"] == 4
