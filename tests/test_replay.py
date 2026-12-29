"""The replay uses only the signal that has been seen. Rules: docs/display_rules.md, section 9."""

import numpy as np
import pytest

from scripts.build_demo import changes, join
from tests.site_files import WEB, _body, record, shown_ids
from tests.test_measure import FS, bells, falling, put, rate
from viewer.hour import read_hour, read_so_far


def _hour() -> tuple[np.ndarray, np.ndarray]:
    fhr = put(falling([300, 700, 1300, 2500, 3100], length=70), 1700, 2000, -45)
    fhr[1000 * FS : 1010 * FS] = 0
    fhr[2200 * FS : 2290 * FS] = 0
    return fhr, bells(range(120, 3500, 240))


@pytest.mark.parametrize("minute", [1, 5, 10, 17, 29, 34, 45, 59])
def test_no_later_signal_can_change_what_is_shown(minute: int) -> None:
    fhr, uc = _hour()
    now = minute * 60 * FS
    seen = read_so_far(fhr, uc, FS, fhr.size, minute)
    rng = np.random.default_rng(minute)
    for later in (np.zeros, np.ones, lambda n: rng.uniform(50, 200, n)):
        other, other_uc = fhr.copy(), uc.copy()
        other[now:], other_uc[now:] = later(fhr.size - now), later(fhr.size - now)
        assert read_so_far(other, other_uc, FS, fhr.size, minute) == seen


def test_nothing_is_marked_after_the_present_minute() -> None:
    fhr, uc = _hour()
    for minute in range(1, 61):
        data = read_so_far(fhr, uc, FS, fhr.size, minute)
        now = 60 * minute
        assert all(part["end"] <= now for name in ("marks", "alerts", "falls_in_30") for part in data[name])
        assert all(v is None for name in ("fhr", "uc") for v in data["trace"][name][now:])
        assert all(v is None for v in data["trace"]["baseline"][now // 10 + 1 :])
        for column in data["columns"]:
            if (column["to"] + 60) > minute:
                assert column["baseline"] is None and column["missing"] is None and column["waiting"]


def test_after_the_last_minute_the_replay_equals_the_reading() -> None:
    fhr, uc = _hour()
    assert read_so_far(fhr, uc, FS, fhr.size, 60) == read_hour(fhr, uc, FS, fhr.size)


def test_a_fall_that_is_going_on_is_not_recovered_yet() -> None:
    fhr = put(rate((60, 140), swing=6), 1200, 1700, -40)
    (alert,) = [a for a in read_so_far(fhr, None, FS, fhr.size, 26)["alerts"] if a["kind"].startswith("fall")]
    assert alert["kind"] == "fall_5" and alert["unrecovered"] == "end" and alert["end"] == 1560


def test_a_gap_at_the_present_minute_is_not_filled_with_later_signal() -> None:
    fhr = rate((60, 140))
    fhr[1195 * FS : 1205 * FS] = 0
    assert read_so_far(fhr, None, FS, fhr.size, 20)["trace"]["fhr"][1195:1200] == [None] * 5
    assert None not in read_so_far(fhr, None, FS, fhr.size, 21)["trace"]["fhr"][1195:1205]


def test_an_hour_that_starts_without_signal_has_no_reading_yet() -> None:
    fhr = rate((60, 140))
    fhr[: 300 * FS] = 0
    data = read_so_far(fhr, None, FS, fhr.size, 4)
    assert data["marks"] == [] and data["hour"]["baseline"] is None and data["alerts"] == []


def test_the_saved_steps_rebuild_every_minute() -> None:
    fhr, uc = _hour()
    minutes = [read_so_far(fhr, uc, FS, fhr.size, m) for m in range(1, 61)]
    steps = changes(minutes)
    built = join(steps, minutes[-1]["trace"])
    assert built == minutes


@pytest.mark.parametrize("record_id", shown_ids()[::15])
def test_the_saved_replay_ends_with_the_saved_reading(record_id: str) -> None:
    steps = _body((WEB / "replay" / f"{record_id}.js").read_text())
    data = record(record_id)
    assert steps["record_id"] == record_id and len(steps["steps"]) == 60
    last = join(steps["steps"], data["trace"])[-1]
    assert last == {key: data[key] for key in last}


def test_the_end_of_the_signal_seen_so_far_is_not_a_gap() -> None:
    fhr = 140 + 4 * np.sin(np.arange(3600 * FS) / FS / 2.4)
    fhr[1150 * FS : 1300 * FS] -= 40
    (fall,) = [m for m in read_so_far(fhr, None, FS, fhr.size, 20)["marks"] if m["kind"] == "fall"]
    assert fall["end"] == 1200 and "near_gap" not in fall


def _going_on(minute_seconds: int) -> dict:
    """The hour at minute 26, with a fall that began so many seconds before."""
    fhr = put(rate((60, 140), swing=2), 1560 - minute_seconds, 1800, -74)
    return read_so_far(fhr, None, FS, fhr.size, 26)


@pytest.mark.parametrize("seconds", [40, 163, 178, 250, 400])
def test_a_fall_that_is_going_on_comes_first_and_is_never_just_under_a_limit(seconds: int) -> None:
    data = _going_on(seconds)
    (k,) = data["alert_groups"]["now"]
    alert = data["alerts"][k]
    assert alert["now"] == pytest.approx(66, abs=3) and alert["seconds"] == pytest.approx(seconds, abs=2)
    others = [n for name in ("heart", "limit") for line in data["alert_groups"][name] for n in (line["main"], *line["details"])]
    assert k not in others and not data["alert_groups"]["limit"]


def test_a_fall_that_has_come_back_is_not_happening_now() -> None:
    fhr = put(rate((60, 140), swing=2), 1300, 1465, -60)
    data = read_so_far(fhr, None, FS, fhr.size, 26)
    assert data["alert_groups"]["now"] == [] and len(data["alert_groups"]["limit"]) == 1


def test_at_the_end_of_the_hour_nothing_is_happening_now_and_an_open_fall_is_not_under_a_limit() -> None:
    fhr = put(rate((60, 140), swing=2), 3435, 3600, -60)
    data = read_hour(fhr, None, FS, fhr.size)
    assert data["alert_groups"]["now"] == [] and data["alert_groups"]["limit"] == []
    assert [data["alerts"][line["main"]]["kind"] for line in data["alert_groups"]["heart"]][0] == "fall_near"
