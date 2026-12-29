"""Returns inside long falls, and the group "Look at first". Rules: docs/display_rules.md, sections 15 and 16."""

import json
from typing import Any

import numpy as np
import pytest

from scripts.measure_accuracy import OUT, checksums
from tests.site_files import index, record, shown_ids
from tests.test_measure import EVERY_4, FS, bells, falling, put, rate
from viewer import display, hour


def long_fall(*returns: tuple[int, int], length: int = 280, depth: float = -40) -> np.ndarray:
    """A fall from 1000 s on, with the rate back at the baseline in each of ``returns`` (seconds of the hour)."""
    fhr = put(rate((60, 140), swing=2), 1000, 1000 + length, depth)
    seconds = np.arange(fhr.size) / FS
    for start, end in returns:  # with a slope of 4 seconds on each side, because a sudden step is a signal jump
        fhr = fhr - depth * np.interp(seconds, [start - 4, start, end, end + 4], [0, 1, 1, 0])
    return fhr


def both(fhr: np.ndarray, uc: np.ndarray | None = None, minutes: int = 60) -> tuple[dict[str, Any], dict[str, Any]]:
    return hour.read_so_far(fhr, uc, FS, fhr.size, minutes), display.read_so_far(fhr, uc, FS, fhr.size, minutes)


def read(fhr: np.ndarray, uc: np.ndarray | None = None) -> dict[str, Any]:
    """As the pages show it."""
    return display.read_hour(fhr, uc, FS, fhr.size)


def only_long(data: dict[str, Any]) -> dict[str, Any]:
    (alert,) = [a for a in data["alerts"] if a["kind"] in ("fall_3", "fall_5")]
    return alert


@pytest.mark.parametrize(
    ("returns", "count"),
    [
        ([], None),
        ([(1100, 1108)], 1),
        ([(1050, 1058), (1120, 1128), (1200, 1208)], 3),
        ([(1100, 1103)], None),  # shorter than 5 seconds
        ([(1002, 1009)], None),  # in the first 10 seconds
    ],
)
def test_returns_inside_a_long_fall_are_counted(returns: list[tuple[int, int]], count: int | None) -> None:
    before, after = both(long_fall(*returns))
    assert only_long(after).get("returns") == count
    assert "returns" not in only_long(before)


def test_a_noise_spike_is_not_a_return() -> None:
    fhr = long_fall()
    fhr[1100 * FS : 1108 * FS] += 45  # jumps up and down again, more than 25 bpm between two samples
    assert "returns" not in only_long(both(fhr)[1])


def test_a_gap_is_not_a_return_and_ends_one() -> None:
    fhr = long_fall()
    fhr[1100 * FS : 1130 * FS] = 0
    assert all("returns" not in a for a in both(fhr)[1]["alerts"])
    fhr = long_fall((1088, 1108))
    fhr[1092 * FS : 1092 * FS + 64] = 0  # 16 seconds: too long to be bridged, and 4 seconds of the return are left
    assert all("returns" not in a for a in both(fhr)[1]["alerts"])


def test_the_count_changes_nothing_else() -> None:
    for fhr in (long_fall((1100, 1108)), falling([700, 1300], length=250)):
        for minutes in (25, 60):
            before, after = both(fhr, bells(EVERY_4), minutes)
            assert [{k: v for k, v in a.items() if k != "returns"} for a in after["alerts"]] == before["alerts"]
            assert {k: v for k, v in after.items() if k not in ("alerts", "alert_groups")} == {k: v for k, v in before.items() if k not in ("alerts", "alert_groups")}


def groups(data: dict[str, Any]) -> dict[str, list[Any]]:
    kinds = [a["kind"] for a in data["alerts"]]
    return {name: [(kinds[line["main"]], [kinds[k] for k in line["details"]]) for line in data["alert_groups"][name]] for name in ("first", "heart", "limit")}


def test_the_first_group_takes_only_the_named_alerts() -> None:
    long = groups(both(put(rate((60, 140), swing=6), 1000, 1400, -40))[1])
    assert [main for main, _ in long["first"]] == ["fall_5"] and all("fall_5" not in (m, *d) for m, d in long["heart"])
    short = groups(both(put(rate((60, 140), swing=6), 1000, 1240, -40))[1])
    assert short["first"] == [] and [main for main, _ in short["heart"]] == ["fall_3"]
    at_end = groups(both(put(rate((60, 140), swing=6), 3390, 3600, -40))[1])
    assert ("fall_3", []) in at_end["first"]
    slow = groups(both(rate((60, 92), swing=6))[1])
    assert slow["first"] == [("slow", [])]
    low = groups(both(rate((60, 140), swing=2), bells(EVERY_4))[1])
    assert ("variability_low", []) in low["first"]


def test_an_alert_that_is_happening_now_is_not_repeated() -> None:
    data = both(put(rate((60, 140), swing=6), 1200, 1800, -60), minutes=27)[1]
    assert len(data["alert_groups"]["now"]) == 1 and data["alert_groups"]["first"] == []


def places(groups: dict[str, Any]) -> list[int]:
    return [k for name in ("first", "heart", "limit") for line in groups[name] for k in (line["main"], *line["details"])] + groups["now"] + groups["signal"]


def expected_first(alert: dict[str, Any]) -> bool:
    return "now" not in alert and (alert["kind"] in ("fall_5", "slow", "variability_low", "variability_30") or (alert["kind"] == "fall_3" and alert.get("unrecovered") == "end"))


def test_every_saved_alert_is_in_one_place_and_only_the_named_ones_are_first() -> None:
    for row in index():
        data = record(row["record_id"])
        found = data["alert_groups"]
        assert sorted(places(found)) == list(range(len(data["alerts"]))), row["record_id"]
        first = [line["main"] for line in found["first"]]
        assert first == [k for k, a in enumerate(data["alerts"]) if expected_first(a)] and not any(line["details"] for line in found["first"])
        assert ("first" in row["filters"]) == bool(first)
        assert ("none" in row["filters"]) == (not found["first"] and not found["heart"] and not found["limit"])


def test_a_main_line_that_did_not_move_is_still_a_main_line() -> None:
    from viewer.measure import group_alerts

    for record_id in shown_ids():
        data = record(record_id)
        plain = [{k: v for k, v in a.items() if k != "returns"} for a in data["alerts"]]
        for name in ("heart", "limit"):
            old = [line["main"] for line in group_alerts(plain)[name] if not expected_first(plain[line["main"]])]
            assert set(old) <= {line["main"] for line in data["alert_groups"][name]}, record_id


def test_the_scored_rules_did_not_change() -> None:
    assert json.loads(OUT.read_text())["rules"] == checksums()
