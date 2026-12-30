"""The invented long falls and the safety rules, without any recording."""

import copy
import json

import numpy as np
import pytest

from ctg.config import repo_root
from scripts import safety_check as check
from scripts import safety_traces as traces
from scripts.expert_check import f1_difference


def test_there_are_enough_long_falls_of_every_kind() -> None:
    for seeds in (traces.DEVELOP, traces.FINAL):
        made = [traces.invent_long(k, seeds) for k in range(check.LONG_TRACES)]
        count = {name: sum(name in check.groups_of(t) for t in made) for name in check.GROUPS}
        assert count["all"] == 600 and min(count.values()) >= 140
        for t in made:
            start, end = t.long
            assert end - start > 180 and 0 < start and (end == traces.SECONDS) == (t.shape == traces.OPEN)
            assert all(b < start or a > end for a, b in t.others)


def test_the_long_fall_is_in_the_signal_and_the_baseline_does_not_know_it() -> None:
    t = traces.invent_long(2, 5)  # over 10 minutes, clean
    start, end = t.long
    rate = t.fhr.reshape(-1, t.fs).mean(axis=1)
    assert np.median(t.baseline[start + 90 : end - 90] - rate[start + 90 : end - 90]) > 20
    assert np.abs(np.diff(t.baseline)).max() < 0.01
    assert np.array_equal(t.fhr, traces.invent_long(2, 5).fhr)


def test_a_change_of_the_baseline_lasts_and_goes_both_ways() -> None:
    for number in range(20):
        t = traces.invent_change(number, 5)
        change = t.baseline[-1] - t.baseline[0]
        assert 10 <= abs(change) <= 25 and (change < 0) == (t.shape == "change down")
        assert np.ptp(t.baseline[-1200:]) == 0 and t.long is None


def _result(found: int = 90, near: float = 95.0, false: int = 0) -> dict:
    return {
        "long": {name: {"found": found, "true": 100} for name in check.GROUPS},
        "change": {name: {"near_percent": near, "long_falls": false, "traces": 100} for name in ("change down", "change up")},
    }


def test_two_points_fewer_is_the_most_in_every_group() -> None:
    old = _result()
    assert all(check.invented_verdict(_result(88, 93.0), old).values())
    for name in check.GROUPS:
        new = copy.deepcopy(old)
        new["long"][name]["found"] = 87
        assert [k for k, fine in check.invented_verdict(new, old).items() if not fine] == [f"long falls, {name}"]
    assert not all(check.invented_verdict(_result(near=92.9), old).values())
    assert not all(check.invented_verdict(_result(false=1), old).values())


def test_the_difference_of_f1_is_paired() -> None:
    old = np.random.default_rng(1).integers(1, 9, (66, 1)) * np.array([5, 10, 10])
    better = old + np.array([1, 0, 0])
    middle, low, high = f1_difference(better, old)
    assert 0 < low < middle < high and middle == pytest.approx(2 * 66 / (20 * old[:, 0].sum() / 5))
    assert f1_difference(old, old) == (0, 0, 0)


def test_the_rules_are_in_writing() -> None:
    text = (repo_root() / "docs" / "expert_check_rules.md").read_text()
    for part in (f"{traces.DEVELOP} while", f"{traces.FINAL} for the final", "after seeing the results of versions 1 to 4", f"{check.LONG_TRACES} one-hour", f"{check.CHANGE_TRACES} invented", "Part 2 and the results of versions 1 to 4 stay"):
        assert part in text, part


def test_one_lost_long_fall_is_enough_to_fail() -> None:
    rises = {"accelerations": {"invented": 5, "invented_other_traces": 5, "traces": 50, "other_traces": 50}}
    old = _result() | rises
    fine = {"lost_first": [{"alert": "variability_30"}]}
    assert all(check.safe_verdict(old, old, fine).values())
    assert not check.safe_verdict(old, old, {"lost_first": [{"alert": "fall_3"}]})["no long fall lost in Look at first"]
    more = _result() | {"accelerations": rises["accelerations"] | {"invented": 6}}
    assert not check.safe_verdict(more, old, fine)["accelerations invented per hour"]


def test_the_document_has_the_saved_numbers() -> None:
    saved = json.loads(check.OUT.read_text())
    text = (repo_root() / "docs" / "safety_check.md").read_text()
    for rows in check.tables(saved).values():
        assert all(row in text for row in rows)
    assert saved["present"]["seeds"] == traces.FINAL and [name for name in check.NEW if all(saved[name]["verdict"].values())] == ["5"]
    shown = json.loads((repo_root() / "docs" / "rises_change.json").read_text())
    assert shown["same_shallow_falls"] == shown["same_accelerations_as_scored"] == 149 and f"**Shallow falls** of 10 to 15 bpm: {shown['shallow'][0]} now, {shown['shallow'][1]} then" in text
    assert shown["same_baseline_falls_and_alerts"] == 149 and f"Accelerations marked: {shown['accelerations'][0]} now, {shown['accelerations'][1]} then" in text
