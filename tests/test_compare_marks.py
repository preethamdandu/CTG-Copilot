"""The fixed sets and the comparison of answer files. All answers here are invented for the test."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ctg.config import repo_root
from scripts.choose_sets import can_be_chosen, choose
from scripts.compare_marks import code_marks, compare, read_answers, study_ids
from tests.site_files import WEB, index, record


def _file(path: Path, recordings: dict) -> Path:
    path.write_text(json.dumps({"format": "ctg-marks-1", "recordings": recordings}))
    return path


def _row(falls=(), contractions=(), finished: bool = True) -> dict:
    return {"finished": finished, "falls": [list(m) for m in falls], "contractions": [list(m) for m in contractions]}


def test_the_sets_follow_the_written_rule() -> None:
    sets = choose()
    text = (WEB / "sets.js").read_text()
    assert json.dumps(sets) in text
    assert len(sets["study"]) == len(set(sets["study"])) == 20 and len(sets["practice"]) == 10
    assert not set(sets["study"]) & set(sets["practice"])
    rows = {row["record_id"]: row for row in index()}
    assert all(can_be_chosen(rows[i], record(i)) and not rows[i]["v7"] for i in sets["study"] + sets["practice"])


def test_agreement_counts_pairs_of_both_readers(tmp_path: Path) -> None:
    one, two = study_ids()[:2]
    first = read_answers(_file(tmp_path / "a.json", {one: _row([(100, 200), (500, 600)]), two: _row([(0, 60)])}))
    second = read_answers(_file(tmp_path / "b.json", {one: _row([(110, 190), (900, 950)]), two: _row(finished=False)}))
    assert set(second) == {one}
    row = compare(first, second)["falls"]
    assert (row["first"], row["second"], row["pairs"], row["agreement"], row["recordings"]) == (2, 2, 1, 50, 1)
    assert compare(first, second)["contractions"]["agreement"] is None


def test_the_marks_of_the_code_agree_with_the_code(tmp_path: Path) -> None:
    rows = {i: _row(marks["falls"], marks["contractions"]) for i in study_ids() for marks in [code_marks(i)[0]]}
    result = compare(read_answers(_file(tmp_path / "a.json", rows)), None)
    assert result["falls"]["agreement"] == result["contractions"]["agreement"] == 100


@pytest.mark.parametrize(
    "text",
    ['{"format": "other"}', "[]", '{"format": "ctg-marks-1", "recordings": {"9999": {"finished": true, "falls": [], "contractions": []}}}'],
)
def test_a_wrong_file_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "Jane Doe.json"
    path.write_text(text)
    with pytest.raises(ValueError):
        read_answers(path)
    run = subprocess.run([sys.executable, "scripts/compare_marks.py", str(path)], cwd=repo_root(), env={"PYTHONPATH": "."}, capture_output=True, text=True)
    assert run.returncode and "File 1 cannot be used" in run.stderr and "Jane" not in run.stderr


def test_the_script_prints_every_pair_and_no_file_name(tmp_path: Path) -> None:
    one = study_ids()[0]
    paths = [str(_file(tmp_path / f"Jane{k}.json", {one: _row([(100 + k, 200)])})) for k in range(3)]
    out = subprocess.run([sys.executable, "scripts/compare_marks.py", *paths], cwd=repo_root(), env={"PYTHONPATH": "."}, capture_output=True, text=True, check=True).stdout
    for pair in ("Reader 1 and Reader 2", "Reader 1 and Reader 3", "Reader 2 and Reader 3", "Reader 1 and Code", "Reader 3 and Code"):
        assert out.count(pair) == 2
    assert "Jane" not in out and "does not say who is right" in out


def test_types_are_compared_between_readers_only(tmp_path: Path) -> None:
    one = study_ids()[0]
    a = read_answers(_file(tmp_path / "a.json", {one: _row([(100, 200, "late"), (500, 600, "early"), (900, 950)])}))
    b = read_answers(_file(tmp_path / "b.json", {one: _row([(110, 190, "late"), (500, 600, "variable"), (900, 950, "late")])}))
    row = compare(a, b)["types"]
    assert (row["pairs"], row["same"]) == (2, 1)
    assert "types" not in compare(a, None)


def test_an_unknown_type_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        read_answers(_file(tmp_path / "a.json", {study_ids()[0]: _row([(100, 200, "Jane")])}))
