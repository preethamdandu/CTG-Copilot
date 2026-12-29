"""The invented traces, the matching and the published accuracy numbers. Rules: docs/accuracy_rules.md."""

import json

import numpy as np
import pytest

from ctg.config import repo_root
from scripts.invented_traces import SEEDS, SETS, invent
from scripts.matching import pair
from scripts.measure_accuracy import FIRST, OUT, checksums, measure, table_rows
from tests.site_files import WEB

TRY = 1  # seeds for these tests, not those of the published test


def test_events_are_paired_once_by_half_of_the_longer_one() -> None:
    assert pair([(0, 100)], [(50, 60)]) == []  # a mark ten times too short is not found
    assert pair([(0, 100)], [(0, 50)]) == [(0, 0)] and pair([(0, 100)], [(0, 49)]) == []
    assert pair([(0, 100)], [(80, 180)]) == []
    assert pair([(0, 40), (60, 100)], [(0, 100)]) == []  # joined: neither is half of it
    assert pair([(0, 100), (100, 200)], [(90, 210), (5, 95)]) == [(1, 0), (0, 1)]
    assert pair([], [(0, 1)]) == []


@pytest.mark.parametrize("name", SETS)
def test_an_invented_trace_is_an_hour_with_known_events(name: str) -> None:
    trace = invent(name, 3, TRY)
    assert trace.fhr.size == trace.uc.size == 3600 * trace.fs and trace.baseline.size == 3600
    assert trace.contractions and all(0 <= a < b <= 3600 for a, b in trace.contractions)
    missing = float((trace.fhr == 0).mean())
    assert 0.04 < missing < 0.35 if name in ("gaps", "hard") else missing == 0
    assert np.array_equal(trace.fhr, invent(name, 3, TRY).fhr) and not np.array_equal(trace.fhr, invent(name, 3, TRY + 1).fhr)


def test_a_true_fall_goes_from_where_it_was_built_to_start_to_where_it_ends() -> None:
    kinds = set()
    for name in SETS:
        for number in range(12):
            trace = invent(name, number, TRY)
            below = trace.baseline - trace.curve
            for start, end, kind in trace.falls:
                kinds.add(kind)
                assert end - start >= 15 and below[start + 1 : end - 1].min() > 0
                assert below[start:end].max() > (10 if kind == "shallow" else 18)
                assert abs(below[max(0, start - 3)]) < 0.01 and abs(below[min(3599, end + 3)]) < 0.01
    assert kinds == {"quick", "short", "slow", "slow, after the peak", "shallow", "prolonged"}


def test_the_low_set_has_low_variability_and_no_accelerations() -> None:
    for number in range(6):
        trace = invent("low", number, TRY)
        first, last = trace.low
        assert last - first >= 35 * 60 and not trace.accelerations
        assert np.std(trace.fhr.reshape(-1, 4).mean(axis=1)[first:last] - trace.curve[first:last]) < 1.6
    assert invent("noisy", 0, TRY).low is None


def test_the_invented_traces_do_not_use_the_measuring_code() -> None:
    text = (repo_root() / "scripts" / "invented_traces.py").read_text()
    assert "viewer" not in text and "ctg" not in text


def test_the_script_runs_on_other_seeds() -> None:
    report = measure(TRY, 2)
    assert set(SETS) < set(report) and table_rows(report)


def test_the_saved_numbers_come_from_the_frozen_rules() -> None:
    saved = json.loads(OUT.read_text())
    assert saved["rules"] == checksums() and saved["seeds"] == SEEDS != TRY
    assert json.loads(json.dumps(measure())) == saved


def test_the_page_shows_every_set_with_the_saved_numbers() -> None:
    page = " ".join((WEB / "results.html").read_text().split())
    assert "How accurate are the readings on invented traces?" in page and "easier than real" in page
    for row in table_rows(json.loads(OUT.read_text())):
        assert row in page, row


def test_the_first_results_stay_on_the_page_with_the_reason_for_the_change() -> None:
    first = json.loads(FIRST.read_text())
    types = [first[name]["types"][kind] for name in ("clean", "noisy", "gaps", "hard") for kind in ("early", "late")]
    assert (sum(t["right"] for t in types), sum(t["found"] for t in types)) == (94, 749)
    page = " ".join((WEB / "results.html").read_text().split())
    assert "94 of 749" in page and "does not name the type of fall" in page and "Why the test changed" in page
    for sort, words in (("falls", "Decelerations"), ("accelerations", "Accelerations"), ("contractions", "Contractions")):
        for name in ("clean", "noisy", "gaps", "hard"):
            r = first[name][sort]
            assert f'<th scope="row">{words}, {name}</th><td>{r["true"]}</td><td>{r["found"]}</td><td>{r["missed"]}</td><td>{r["invented"]}</td></tr>' in page
