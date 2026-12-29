"""The search for the causes, on invented heart rates."""

import json

import numpy as np

from ctg.config import repo_root
from scripts import expert_causes
from scripts.expert_causes import acceleration_cause, long_fall_cause, read_with, site_line
from scripts.expert_check import FS, site_reading

FLAT = np.full(3600 * FS, 140.0)


def _with(bumps: list[tuple[int, int, float]]) -> np.ndarray:
    rate = FLAT.copy()
    for start, end, bpm in bumps:
        rate[start * FS : end * FS] += bpm
    return rate


def test_the_parts_put_together_are_the_reading_of_the_site() -> None:
    rng = np.random.default_rng(1)
    rate = np.r_[_with([(600, 700, -30), (1500, 1750, -25), (2400, 2430, 25)]), _with([(900, 940, 30)])[: 1500 * FS]] + rng.normal(0, 2, 5100 * FS)
    rate[2000 * FS : 2050 * FS] = np.nan
    line, events = read_with(rate, site_line)
    expected_line, expected = site_reading(rate, np.zeros(rate.size))
    assert events == expected and events["long"]
    known = np.isfinite(expected_line)
    assert np.allclose(line[known], expected_line[known], atol=0.11)


def test_causes_of_a_long_fall_that_the_experts_do_not_have() -> None:
    event, high = (1000.0, 1300.0), FLAT + 8
    assert long_fall_cause(event, high, FLAT, [], []) == "baseline too high"
    assert long_fall_cause(event, FLAT - 8, FLAT, [], []) == "baseline too low"
    same = [(1010.0, 1290.0)]  # still long when read with the experts' baseline
    assert long_fall_cause(event, high, FLAT, same, [(1000.0, 1100.0), (1150.0, 1290.0)]) == "falls joined"
    assert long_fall_cause(event, high, FLAT, same, [(1050.0, 1200.0)]) == "one shorter fall of the experts"
    assert long_fall_cause(event, high, FLAT, same, [(1050.0, 1290.0)]) == "matched or left out elsewhere"
    assert long_fall_cause(event, high, FLAT, same, []) == "no fall of the experts"


def test_causes_of_a_missed_acceleration() -> None:
    event = (1000.0, 1040.0)

    def cause(rate: np.ndarray, line: np.ndarray, found: bool) -> str:
        return acceleration_cause(event, rate, line, FLAT, found)

    good = _with([(1000, 1040, 25)])
    assert cause(good, FLAT + 12, True) == "baseline too high" and cause(good, FLAT - 12, True) == "baseline too low"
    assert cause(_with([(1000, 1040, 12)]), FLAT, False) == "under 15 bpm"
    assert cause(_with([(1000, 1040, 12), (1010, 1020, 8)]), FLAT, False) == "15 bpm for under 15 seconds"
    gap = good.copy()
    gap[1005 * FS : 1020 * FS] = np.nan
    assert cause(gap, FLAT, False) == "missing signal"
    assert cause(good, FLAT, False) == "other"


def test_the_saved_counts_add_up_to_the_published_ones() -> None:
    saved = json.loads(expert_causes.OUT.read_text())
    site = json.loads((repo_root() / "docs" / "expert_check.json").read_text())["events"]["This site"]
    assert sum(saved["long_falls"].values()) == site["long"]["marked"] - site["long"]["found"] == 52
    assert sum(saved["accelerations"].values()) == site["accelerations"]["experts"] - site["accelerations"]["found"] == 342
    text = " ".join((repo_root() / "docs" / "expert_causes.md").read_text().split())
    for group in ("long_falls", "accelerations"):
        for name, number in saved[group].items():
            assert f"| {name} | {number} |" in text, name
