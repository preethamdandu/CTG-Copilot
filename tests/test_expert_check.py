"""The check against human experts. Every trace and mark here is invented; no FHRMA data is in this repository."""

import json
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest

from ctg.config import repo_root
from scripts import expert_check, expert_madi
from scripts.expert_check import Expert, clean_rate, f1, keep_events, match, read_fhr, site_reading, spans, window_edges

FS = 4
DATA = expert_check.FOLDER / "traindata"


def _file(path: Path, samples: list[tuple[int, int, int]]) -> Path:
    path.write_bytes(struct.pack("<I", 1234) + b"".join(struct.pack("<HHBB", a * 4, b * 4, c * 2, 77) for a, b, c in samples))
    return path


def test_the_file_format_and_the_larger_rate(tmp_path: Path) -> None:
    rate, uc = read_fhr(_file(tmp_path / "train01.fhr", [(140, 0, 10), (0, 130, 20), (120, 125, 100)]))
    assert rate.tolist() == [140, 130, 125] and uc.tolist() == [10, 20, 100]


def test_a_blind_file_is_never_read(tmp_path: Path) -> None:
    with pytest.raises(PermissionError):
        read_fhr(_file(tmp_path / "test01.fhr", [(140, 0, 10)]))
    with pytest.raises(PermissionError):
        read_fhr(_file(tmp_path / "other.fhr", [(140, 0, 10)]))


def test_what_is_missing() -> None:
    rate = np.array([49.0, 50, 220, 221] + [140.0] * 476)
    got = clean_rate(rate, np.array([[1.0, 1.5]]))  # minutes
    assert np.isnan(got[[0, 3]]).all() and got[1] == 50 and got[2] == 220
    assert np.isnan(got[240:360]).all() and np.isfinite(got[4:240]).all() and np.isfinite(got[360:]).all()


def test_marks_without_an_event_and_with_one_event() -> None:
    assert spans(np.zeros(0)).shape == (0, 2) and spans(np.array([1.0, 2.0])).tolist() == [[1.0, 2.0]]


def test_the_windows_are_counted_back_from_the_end() -> None:
    assert window_edges(9000 * FS) == [1800, 5400] and window_edges(3600 * FS) == [] and window_edges(1200 * FS) == []
    assert window_edges(9000 * FS + 3) == [1800.75, 5400.75]  # not a whole number of seconds


def test_which_events_are_left_out() -> None:
    rate = np.full(7200 * FS, 140.0)
    rate[1000 * FS : 1040 * FS] = np.nan
    events = [(1000.0, 1100.0), (1000.0, 1130.0), (2000.0, 2100.0), (2050.0, 2200.0), (3550.0, 3650.0), (3500.0, 3600.0), (5000.0, 5100.0), (7100.0, 7200.0)]
    kept = keep_events(events, rate, np.array([[2000 / 60, 2100 / 60]]))
    # 40 of 100 s missing: out. 40 of 130: in. Inside the part not to analyse: out. A third of it inside: in.
    # Over the edge between two windows, or cut off by it: out. The end of the recording is no such edge.
    assert kept == [(1000.0, 1130.0), (2050.0, 2200.0), (5000.0, 5100.0), (7100.0, 7200.0)]


def test_matching_is_one_to_one_with_the_largest_overlap_first() -> None:
    assert match([(0, 100)], [(0, 30), (20, 100)]) == [(0, 1)]
    assert match([(0, 50)], [(45, 90)]) == []  # exactly 5 seconds
    assert match([(0, 50)], [(44, 90)]) == [(0, 0)]
    assert match([(0, 100), (90, 200)], [(80, 210)]) == [(1, 0)]
    assert f1(3, 4, 5) == pytest.approx(2 * 3 / 9)


def test_the_site_reads_every_part_of_a_recording_once(monkeypatch: pytest.MonkeyPatch) -> None:
    seconds = np.arange(5400 * FS) / FS
    rate = 140 + 4 * np.sin(2 * np.pi * seconds / 15)
    for start in (600, 3000):
        rate[start * FS : (start + 60) * FS] -= 40
    rate[4000 * FS : 4040 * FS] += 25
    line, events = site_reading(rate, np.full(rate.size, 5.0))
    assert line.size == rate.size and np.nanmax(np.abs(line - 140)) < 3
    assert [a for a, _b in events["falls"]] == pytest.approx([600, 3000], abs=3)
    assert [a for a, _b in events["accelerations"]] == pytest.approx([4000], abs=4)


# ---- MADI


def test_equal_baselines_give_zero_and_a_known_shift_gives_the_known_value() -> None:
    rate = np.full(3000, 140.0)
    assert expert_madi.madi(rate, rate, rate) == 0
    # The distance to the expert is 0, to the other 10: 100 / ((0 + 3) * (10 + 3) + 100)
    assert expert_madi.madi(rate, rate, rate + 10) == pytest.approx(100 / (3 * 13 + 100))


def test_madi_by_a_slow_direct_count() -> None:
    rng = np.random.default_rng(1)
    rate = 140 + rng.normal(0, 5, 1000)
    rate[300:350] = 0
    one, two = 138 + rng.normal(0, 1, 1000), 145 + rng.normal(0, 1, 1000)
    x, a, b = (v[rate != 0] for v in (rate, one, two))
    parts = []
    for i in range(120, x.size - 120):  # the minute around each sample, by its place among the valid ones
        near = slice(i - 119, i + 121)
        d1, d2 = (np.sqrt(np.mean((v[near] - x[near]) ** 2)) + 3 for v in (a, b))
        parts.append((a[i] - b[i]) ** 2 / (d1 * d2 + (a[i] - b[i]) ** 2))
    assert expert_madi.madi(rate, one, two) == pytest.approx(np.mean(parts))


def test_the_cleaning_removes_short_pieces_and_pieces_at_another_level() -> None:
    rate = np.full(2000, 140.0)
    rate[100:200] = 0
    rate[150:160] = 140  # 2.5 seconds
    rate[400:520] = 0
    rate[410:500] = 80  # 22 seconds, far below both sides
    rate[800:920] = 0
    rate[810:900] = 120  # not far enough
    got = expert_madi.remove_small_parts(rate)
    assert (got[100:200] == 0).all() and (got[400:520] == 0).all() and (got[810:900] == 120).all()


def test_the_last_minute_and_the_parts_not_to_analyse_are_left_out() -> None:
    expert = Expert("train01.fhr", np.full(2400, 140.0), np.zeros((0, 2)), np.zeros((0, 2)), np.zeros((0, 2)), np.array([[1.0, 2.0]]))
    rate = expert_madi.scored_rate(np.full(2400, 140.0), expert)
    assert (rate[240:480] == 0).all() and (rate[-240:] == 0).all() and np.count_nonzero(rate) == 2400 - 480


# ---- the data, and what is published


def test_nothing_of_the_dataset_is_in_the_repository() -> None:
    ignored = subprocess.run(["git", "check-ignore", "data/external/fhrma"], cwd=repo_root(), capture_output=True, check=False).returncode
    files = subprocess.run(["git", "ls-files"], cwd=repo_root(), capture_output=True, text=True, check=False).stdout.splitlines()
    if not files:
        pytest.skip("not a git copy")
    assert ignored == 0 and not [f for f in files if f.startswith("data/external") or f.endswith((".fhr", ".fhrm", ".mat", ".m"))]


@pytest.mark.skipif(not DATA.is_dir(), reason="needs the FHRMA download")
def test_the_published_methods_give_the_known_madi() -> None:
    known = {"WMFB_orig": 6.42, "L_std": 10.36, "H_std": 13.33, "W_std": 11.93}
    for name, value in known.items():
        assert expert_madi.method_madi(name) == pytest.approx(value, abs=0.1), name


@pytest.mark.skipif(not DATA.is_dir(), reason="needs the FHRMA download")
def test_only_the_66_training_files_are_used() -> None:
    experts = expert_check.experts()
    assert len(experts) == 66 and all(e.name.startswith("train") for e in experts)
    assert not (expert_check.FOLDER / "testdata").exists()


def test_the_saved_numbers_are_totals_only() -> None:
    saved = json.loads((repo_root() / "docs" / "expert_check.json").read_text())
    assert "train" not in json.dumps(saved).replace("traindata", "") and saved["recordings"] == 66


def _page(path: str) -> str:
    return " ".join((repo_root() / path).read_text().split())


def test_the_results_page_shows_the_saved_numbers_weak_spots_first() -> None:
    saved, page = json.loads(expert_check.OUT.read_text()), _page("web/results.html")
    part = page[page.index('<section id="expert-check">') : page.index('<section id="readings-accuracy">')]
    for row in expert_check.table_rows(saved):
        assert row in part, row
    site = saved["events"][expert_check.SITE]
    rises, falls, long = site["accelerations"], site["falls"], site["long"]
    for words in (
        f"{rises['found']} of {rises['experts']} found", f"{rises['marked'] - rises['found']} of its {rises['marked']} marks",
        f"marks {long['marked']}, the experts {long['experts']}", f"Only {long['found']} of the {long['marked']}",
        f"{falls['found']} of {falls['experts']} found", f"{falls['marked'] - falls['found']} of its {falls['marked']} marks",
        f"{saved['baseline'][expert_check.SITE]['madi']:.2f}%", "released for building methods", "expert consensus",
        "released by a research team in Lille, France", "exact origin was not checked",
    ):
        assert words in part, words
    assert part.index("Accelerations are the weakest") < part.index("<table")
    assert "10.1016/j.bspc.2018.10.002" in part and "10.1016/j.compbiomed.2019.103468" in part


def test_the_readme_gives_the_same_numbers() -> None:
    saved, text = json.loads(expert_check.OUT.read_text()), _page("README.md")
    site = saved["events"][expert_check.SITE]
    assert f"MADI {saved['baseline'][expert_check.SITE]['madi']:.2f}%" in text
    assert f"F1 {site['falls']['f1']} for falls and {site['accelerations']['f1']} for accelerations" in text
    assert f"{site['long']['marked']} falls over 3 minutes, the experts {site['long']['experts']}" in text
    assert "released by a research team in Lille, France" in text and "exact origin was not checked" in text


def test_the_folds_are_fixed_and_hold_every_recording_once() -> None:
    names = [f"train{k:02d}.fhr" for k in range(1, 67)]
    folds = expert_check.folds(names)
    assert folds == expert_check.folds(names[::-1])  # the order of the files does not matter
    assert sorted(name for fold in folds for name in fold) == names and sorted(map(len, folds)) == [13, 13, 13, 13, 14]
    text = _page("docs/expert_check_rules.md")
    assert f"seed {expert_check.FOLD_SEED}" in text and f"{expert_check.FOLDS} fixed folds" in text


def _totals(falls: float = 0.708, rises: float = 0.465, matched: int = 28, unmatched: int = 52) -> dict[str, float]:
    return {"falls_f1": falls, "accelerations_f1": rises, "long_matched": matched, "long_unmatched": unmatched}


OLD_MADI = np.linspace(4.0, 30.0, 66)


def test_the_interval_is_of_the_paired_difference_and_repeats() -> None:
    lower = expert_check.madi_difference(OLD_MADI - 2, OLD_MADI)
    assert lower == expert_check.madi_difference(OLD_MADI - 2, OLD_MADI) and lower == pytest.approx((-2, -2, -2))
    middle, low, high = expert_check.madi_difference(OLD_MADI + np.tile([-6.0, 6.0], 33), OLD_MADI)
    assert low < 0 < high and low <= middle <= high


@pytest.mark.parametrize(
    ("change", "totals", "better"),
    [
        (-2.0, _totals(unmatched=51), True),
        (-2.0, _totals(0.75, 0.6, 30, 20), True),
        (0.0, _totals(0.75, 0.6, 30, 20), False),
        (2.0, _totals(0.75, 0.6, 30, 20), False),
        (-2.0, _totals(falls=0.7079, unmatched=20), False),
        (-2.0, _totals(rises=0.4649, unmatched=20), False),
        (-2.0, _totals(matched=27, unmatched=20), False),
        (-2.0, _totals(), False),  # fewer unmatched long falls, not as many
    ],
)
def test_what_counts_as_better(change: float, totals: dict[str, float], better: bool) -> None:
    assert expert_check.is_better(OLD_MADI + change, totals, OLD_MADI, _totals()) is better


def test_a_lower_median_is_not_enough_when_the_interval_reaches_zero() -> None:
    new = OLD_MADI + np.tile([-6.0, 5.0], 33)
    assert np.median(new) < np.median(OLD_MADI)
    assert not expert_check.is_better(new, _totals(unmatched=20), OLD_MADI, _totals())


def test_the_rules_say_what_the_code_does() -> None:
    text = _page("docs/expert_check_rules.md")
    for words in (
        "entirely below zero", "(28)", "(52)", "At most 8 versions", "only the later blind test is independent proof", "no new version had been tried yet",
        f"{expert_check.RESAMPLES} resamples", f"seed {expert_check.RESAMPLE_SEED}", "exact origin was not checked",
    ):
        assert words in text, words
    assert "hospital group" not in text
