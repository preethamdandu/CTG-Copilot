"""The fixed sets and the comparison of answer files. All answers here are invented for the test."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ctg.config import repo_root
from scripts.choose_sets import can_be_chosen, choose
from scripts.compare_marks import code_answers, compare, read_answers
from tests.site_files import WEB, index, record

WINDOWS = choose()["windows"]
A = WINDOWS[0]


def _row(falls=(), contractions=(), finished: bool = True, **more) -> dict:
    marks = {"falls": [list(m) for m in falls], "contractions": [list(m) for m in contractions]}
    seen = {f"{sort}_seen": "marked" if found else "none" for sort, found in marks.items()}
    return {"finished": finished, **marks, **seen, "baseline": 135, "variability": "inside", "impression": "normal"} | more


def _file(path: Path, recordings: dict, reader: str = "AAAAAA", **more) -> Path:
    path.write_text(json.dumps({"format": "ctg-study-2", "reader": reader, "role": "", "years": "", "recordings": recordings} | more))
    return path


def _run(*paths: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "scripts/compare_marks.py", *map(str, paths)], cwd=repo_root(), env={"PYTHONPATH": "."}, capture_output=True, text=True)


def test_the_sets_follow_the_written_rule() -> None:
    sets = choose()
    text = (WEB / "sets.js").read_text()
    assert json.dumps(sets) in text
    assert len(sets["study"]) == len(set(sets["study"])) == 20 and len(sets["practice"]) == 10
    assert not set(sets["study"]) & set(sets["practice"])
    rows = {row["record_id"]: row for row in index()}
    assert all(can_be_chosen(rows[i], record(i)) and not rows[i]["v7"] for i in sets["study"] + sets["practice"])


def test_agreement_counts_pairs_with_half_of_the_longer_mark(tmp_path: Path) -> None:
    first = read_answers(_file(tmp_path / "a.json", {"1": _row([(A + 100, A + 200), (A + 400, A + 420)]), "2": _row()}))
    second = read_answers(_file(tmp_path / "b.json", {"1": _row([(A + 110, A + 190), (A + 390, A + 480)]), "2": _row(finished=False)}))
    assert set(second["recordings"]) == {"1"}
    total = compare(first, second)["total"]
    row = total["falls"]
    assert (row["first"], row["second"], row["pairs"], row["agreement"], row["recordings"]) == (2, 2, 1, 50, 1)
    assert (row["start"], row["start_size"], row["length"], row["length_size"]) == (-10, 10, 20, 20)
    assert total["contractions"]["agreement"] is None


def test_no_marks_and_not_assessed_are_different(tmp_path: Path) -> None:
    unseen = {"falls_seen": "cannot assess", "baseline": "", "variability": ""}
    first = read_answers(_file(tmp_path / "a.json", {"1": _row([(A + 100, A + 200)]), "2": _row(**unseen)}))
    second = read_answers(_file(tmp_path / "b.json", {"1": _row(**unseen), "2": _row(**unseen)}))
    row = compare(first, second)["total"]["falls"]
    assert (row["recordings"], row["not_assessed"], row["first"], row["agreement"]) == (0, 2, 0, None)
    third = read_answers(_file(tmp_path / "c.json", {"1": _row()}))
    row = compare(first, third)["total"]["falls"]
    assert (row["recordings"], row["first"], row["second"], row["agreement"]) == (1, 1, 0, 0)


def test_the_answers_to_the_questions_are_compared(tmp_path: Path) -> None:
    first = read_answers(_file(tmp_path / "a.json", {str(k): _row(baseline=130, impression="normal") for k in (1, 2, 3)}))
    second = read_answers(_file(tmp_path / "b.json", {
        "1": _row(baseline=135, impression="suspicious"), "2": _row(baseline=136), "3": _row(baseline="cannot assess", variability="below")}))
    total = compare(first, second)["total"]
    assert [total[name] for name in ("baseline", "variability", "impression")] == [{"same": 1, "of": 2}, {"same": 2, "of": 3}, {"same": 2, "of": 3}]
    assert "impression" not in compare(first, None)["total"]


def test_the_marks_of_the_code_agree_with_the_code(tmp_path: Path) -> None:
    rows, without = {}, 0
    for place, start in enumerate(WINDOWS, 1):
        code = code_answers(str(place))
        inside = {sort: [m for m in code[sort] if start <= m[0] < start + 600] for sort in ("falls", "contractions")}
        if not code["contractions_counted"]:
            inside["contractions"] = [(start + 10, start + 80)]
            without += 1
        rows[str(place)] = _row(**inside)
    result = compare(read_answers(_file(tmp_path / "a.json", rows)), None)["total"]
    assert result["falls"]["agreement"] == result["contractions"]["agreement"] == 100
    assert result["falls"]["start"] == result["falls"]["length"] == 0
    assert result["contractions"]["left_out"] == without


def test_a_mark_of_the_code_that_starts_just_before_the_window_can_be_a_partner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    second = WINDOWS[1]
    code = code_answers("2") | {"falls": [(second - 5, second + 60), (second - 90, second + 3)]}
    monkeypatch.setattr("scripts.compare_marks.code_answers", lambda _place: code)
    row = compare(read_answers(_file(tmp_path / "a.json", {"2": _row([(second, second + 60)])})), None)["total"]["falls"]
    assert (row["first"], row["second"], row["pairs"], row["agreement"]) == (1, 1, 1, 100)  # the other one is not counted at all


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ('{"format": "other"}', "not an answer file"),
        ("[]", "not an answer file"),
        ('{"format": "ctg-marks-1", "recordings": {}}', "older version of the study"),
        ('{"format": "ctg-study-2", "reader": "AAAAAA", "role": "", "years": "", "recordings": {"21": {}}}', "not in the study"),
        ('{"format": "ctg-study-2", "reader": "Jane Doe", "role": "", "years": "", "recordings": {}}', "reader code"),
    ],
)
def test_a_wrong_file_is_refused_with_the_reason(tmp_path: Path, text: str, words: str) -> None:
    path = tmp_path / "Jane Doe.json"
    path.write_text(text)
    with pytest.raises(ValueError, match=words):
        read_answers(path)
    run = _run(path)
    assert run.returncode and "File 1 cannot be used" in run.stderr and words in run.stderr and "Jane" not in run.stderr


@pytest.mark.parametrize("change", [
    {"falls": [[A + 700, A + 720]]}, {"falls": [[A + 100, A + 200, "Jane"]]}, {"falls_seen": "none", "falls": [[A + 100, A + 200]]}, {"falls_seen": ""}, {"variability": "Jane"}, {"baseline": 900}])
def test_a_wrong_answer_is_refused(tmp_path: Path, change: dict) -> None:
    with pytest.raises(ValueError):
        read_answers(_file(tmp_path / "a.json", {"1": _row([(A + 100, A + 200)]) | change}))


def test_the_script_prints_every_pair_and_each_recording(tmp_path: Path) -> None:
    paths = [_file(tmp_path / f"Jane{k}.json", {"1": _row([(A + 100 + k, A + 200)]), "2": _row()}, code) for k, code in enumerate(("AAAAAA", "BBBBBB", "CCCCCC"))]
    out = _run(*paths).stdout
    for pair in ("AAAAAA and BBBBBB", "AAAAAA and CCCCCC", "BBBBBB and CCCCCC", "AAAAAA and Code", "CCCCCC and Code"):
        assert out.count(f"== {pair} ==") == 1
    assert "Jane" not in out and "does not say who is right" in out
    assert "Recording" in out and "left out because the code gave no count" in out and "Difference in start" in out


def test_two_files_of_one_reader_are_refused(tmp_path: Path) -> None:
    run = _run(_file(tmp_path / "a.json", {"1": _row()}), _file(tmp_path / "b.json", {"1": _row()}))
    assert run.returncode and "same reader code" in run.stderr


def test_types_are_compared_between_readers_only(tmp_path: Path) -> None:
    a = read_answers(_file(tmp_path / "a.json", {"1": _row([(A + 100, A + 200, "late"), (A + 300, A + 350, "early"), (A + 500, A + 550)])}))
    b = read_answers(_file(tmp_path / "b.json", {"1": _row([(A + 110, A + 190, "late"), (A + 300, A + 350, "variable"), (A + 500, A + 550, "late")])}))
    assert compare(a, b)["total"]["types"] == {"same": 1, "of": 2}
    assert "types" not in compare(a, None)["total"]
