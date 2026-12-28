"""The half B runner and scorer, on made-up rows and development records only."""

import pytest

from evals import freeze_final, run_half_b, score_half_b
from evals.freeze import FreezeError
from tests.label_files import needs


def _row(record_id="1", category="normal", **change):
    return {
        **dict.fromkeys(run_half_b.ROW_KEYS),
        "record_id": record_id,
        "status": "completed",
        "category": category,
        "doubtful": False,
    } | change


@pytest.fixture
def ready(monkeypatch, tmp_path):
    """Everything matches, except what a test breaks. Results go to a temporary folder."""
    monkeypatch.setattr(run_half_b, "git", lambda *a: "" if a[0] == "status" else "abc")
    monkeypatch.setattr(run_half_b, "TOOLS", ())
    monkeypatch.setattr(run_half_b, "STARTED", tmp_path / "started.json")
    monkeypatch.setattr(run_half_b, "RUN", tmp_path / "run.json")
    return monkeypatch


@needs("category_model_v6.joblib")
def test_frozen_v7_is_accepted_and_anything_else_is_refused(ready) -> None:
    assert run_half_b.verify()["freeze_sha256"] == run_half_b.V7_FREEZE
    with ready.context() as m:
        m.setattr(freeze_final, "problems", lambda: ["agent/category_model.py: changed"])
        with pytest.raises(FreezeError, match="changed"):
            run_half_b.verify()
    with ready.context() as m:
        m.setattr(freeze_final, "MANIFEST", run_half_b.ROOT / "evals" / "locked_freeze.json")
        with pytest.raises(FreezeError, match="not the freeze of v7"):
            run_half_b.verify()
    with ready.context() as m:
        m.setattr(run_half_b, "TOOLS", ("README.md",))
        with pytest.raises(FreezeError, match="README.md"):
            run_half_b.verify()
    with ready.context() as m:
        m.setattr(run_half_b, "git", lambda *a: " M x")
        with pytest.raises(FreezeError, match="uncommitted"):
            run_half_b.verify()


@needs("category_model_v6.joblib")
def test_a_training_record_in_half_b_stops_the_run(ready) -> None:
    ready.setattr(run_half_b, "load_category_model", lambda: {"training_record_ids": [min(run_half_b.HALF_B)]})
    with pytest.raises(run_half_b.LeakError):
        run_half_b.verify()


@needs("category_model_v6.joblib")
def test_the_run_needs_the_flag_and_happens_once(ready) -> None:
    with pytest.raises(PermissionError, match="sealed"):
        run_half_b.run()
    assert not run_half_b.STARTED.exists()
    run_half_b.STARTED.write_text("{}")
    with pytest.raises(FileExistsError):
        run_half_b.run()


def test_an_error_is_a_miss_but_a_sealed_file_stops_the_run(monkeypatch) -> None:
    def fail(error):
        def inner(_record_id):
            raise error

        return inner

    monkeypatch.setattr(run_half_b, "signal_check_for_record", fail(ValueError("x")))
    row = run_half_b.answer("1")
    assert (row["status"], row["category"], row["error_type"]) == ("failed", None, "ValueError")
    run_half_b.check_rows([row], ["1"])
    monkeypatch.setattr(run_half_b, "signal_check_for_record", fail(PermissionError("sealed")))
    with pytest.raises(PermissionError):
        run_half_b.answer("1")


def test_rows_with_a_label_or_a_missing_record_are_refused() -> None:
    run_half_b.check_rows([_row()], ["1"])
    with pytest.raises(run_half_b.LeakError):
        run_half_b.check_rows([_row(consensus="normal")], ["1"])
    with pytest.raises(ValueError):
        run_half_b.check_rows([_row()], ["1", "2"])
    with pytest.raises(ValueError):
        run_half_b.check_rows([_row(category=None)], ["1"])


def test_the_reading_follows_the_plan() -> None:
    read = score_half_b.reading
    assert "agrees" in read([0.50, 0.60], [0.10, 0.20])["accuracy"]
    assert "too optimistic" in read([0.40, 0.59], [0.10, 0.20])["accuracy"]
    assert "above" in read([0.60, 0.70], [0.10, 0.20])["accuracy"]
    assert "was exceeded" in read([0.5, 0.6], [0.151, 0.3])["false_alarms"]
    assert "not shown" in read([0.5, 0.6], [0.15, 0.3])["false_alarms"]


def test_doubt_counts_answers_only() -> None:
    rows = [_row(doubtful=True), _row(), _row(category="suspicious"), _row(category=None, doubtful=None)]
    assert score_half_b.doubt(rows, ["normal"] * 4) == {"marked": [1, 1], "not_marked": [1, 2]}


def test_the_plan_counts_add_up() -> None:
    assert sum(score_half_b.CLASS_COUNTS.values()) == run_half_b.N_ELIGIBLE
