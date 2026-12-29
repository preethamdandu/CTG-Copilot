"""The invented traces, the matching and the published accuracy numbers. Rules: docs/accuracy_rules.md."""

import json

import numpy as np
import pytest

from ctg.config import repo_root
from scripts.invented_traces import SETS, invent
from scripts.matching import pair
from scripts.measure_accuracy import OUT, measure, table_rows
from tests.site_files import WEB


def test_events_are_paired_once_by_half_of_the_shorter_one() -> None:
    assert pair([(0, 100)], [(50, 60)]) == [(0, 0)]
    assert pair([(0, 100)], [(80, 180)]) == []  # shares 20 of 100
    assert pair([(0, 40), (60, 100)], [(0, 100)]) == [(0, 0)]  # joined: one pair only
    assert pair([(0, 100), (100, 200)], [(90, 210), (5, 95)]) == [(1, 0), (0, 1)]
    assert pair([], [(0, 1)]) == []


@pytest.mark.parametrize("name", SETS)
def test_an_invented_trace_is_an_hour_with_known_events(name: str) -> None:
    trace = invent(name, 3)
    assert trace.fhr.size == trace.uc.size == 3600 * trace.fs and trace.baseline.size == 3600
    assert trace.contractions and all(0 <= a < b <= 3600 for a, b in trace.contractions)
    below = trace.baseline - trace.curve
    for start, end, _kind in trace.falls:
        assert end - start >= 15 and (below[start:end] >= 15).all()
    missing = float((trace.fhr == 0).mean())
    assert missing == 0 if name in ("clean", "noisy") else 0.04 < missing < 0.35
    assert np.array_equal(trace.fhr, invent(name, 3).fhr)


def test_the_invented_traces_do_not_use_the_measuring_code() -> None:
    text = (repo_root() / "scripts" / "invented_traces.py").read_text()
    assert "viewer" not in text and "ctg" not in text


def test_the_saved_numbers_come_from_the_present_code() -> None:
    assert json.loads(json.dumps(measure())) == json.loads(OUT.read_text())


def test_the_page_shows_every_set_with_the_saved_numbers() -> None:
    page = " ".join((WEB / "results.html").read_text().split())
    assert "How accurate are the readings?" in page and "easier than real" in page
    for row in table_rows(json.loads(OUT.read_text())):
        assert row in page, row


def test_the_type_result_stays_as_the_reason_and_the_timing_is_reported() -> None:
    report = json.loads(OUT.read_text())
    types = [report[name]["types"][kind] for name in SETS for kind in ("early", "late")]
    assert (sum(t["right"] for t in types), sum(t["found"] for t in types)) == (94, 749)
    page = " ".join((WEB / "results.html").read_text().split())
    assert "94 of 749" in page and "does not name the type of fall" in page
    for name in SETS:
        near = report[name]["near_gap"]
        assert near["invented"] == report[name]["falls"]["invented"] and near["found"] < report[name]["falls"]["found"] / 2
        assert set(report[name]["timing"]) == {"falls", "not_clear", "middle_seconds", "within_15_percent"}
