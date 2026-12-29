"""The display measurements in viewer/measure.py, on invented traces. The rules are in docs/display_rules.md."""

import numpy as np
import pytest

from ctg.config import repo_root
from viewer.hour import read_hour

FS = 4
FALLS = ("fall",)


def rate(*parts: tuple[float, float], swing: float = 4) -> np.ndarray:
    """Each part is (minutes, bpm), with a small swing on top."""
    level = np.concatenate([np.full(int(minutes * 60 * FS), float(bpm)) for minutes, bpm in parts])
    return level + swing * np.sin(2 * np.pi * np.arange(level.size) / FS / 15)


def put(fhr: np.ndarray, start: float, end: float, change: float) -> np.ndarray:
    """Move the seconds from start to end by a number of bpm."""
    fhr = fhr.copy()
    fhr[int(start * FS) : int(end * FS)] += change
    return fhr


def bells(starts, length: float = 80, height: float = 50, tone: float = 10, drift: float = 0) -> np.ndarray:
    """Bell-shaped contractions on a resting tone that may drift by ``drift`` units over the hour."""
    seconds = np.arange(3600 * FS) / FS
    uc = tone + drift * seconds / 3600 + 0.3 * np.sin(seconds / 3)
    for start in starts:
        inside = (seconds >= start) & (seconds < start + length)
        uc[inside] += height * np.sin(np.pi * (seconds[inside] - start) / length) ** 2
    return uc


def read(fhr: np.ndarray, uc: np.ndarray | None = None) -> dict:
    return read_hour(fhr, uc, FS, fhr.size)


def marks(data: dict, *kinds: str) -> list[dict]:
    return [mark for mark in data["marks"] if mark["kind"] in kinds]


def drawn(data: dict, minute: float) -> float:
    """The drawn baseline, ``minute`` minutes after the start of the hour."""
    return data["trace"]["baseline"][int(minute * 60 / 10)]


def alerts(data: dict) -> list[str]:
    return [alert["kind"] for alert in data["alerts"]]


# ---- 1. baseline


@pytest.mark.parametrize("minute", [12, 20, 30, 40, 48])
@pytest.mark.parametrize(("before", "after"), [(120, 140), (140, 120)])
def test_a_move_to_a_new_level_is_not_a_fall_or_a_rise(minute: int, before: int, after: int) -> None:
    data = read(rate((minute, before), (60 - minute, after)))
    assert marks(data, *FALLS, "acceleration") == []
    assert drawn(data, minute - 3) == pytest.approx(before, abs=2)
    assert drawn(data, minute + 3) == pytest.approx(after, abs=2)


@pytest.mark.parametrize(("start", "minutes"), [(20, 9), (30, 5), (51, 9), (0.5, 8)])
def test_a_long_fall_does_not_pull_the_baseline_down(start: float, minutes: float) -> None:
    data = read(put(rate((60, 140)), start * 60, (start + minutes) * 60, -50))
    assert min(data["trace"]["baseline"]) > 137
    (fall,) = marks(data, *FALLS)
    assert fall["seconds"] > 180 and fall["end"] - fall["start"] == pytest.approx(60 * minutes, abs=3)


def test_a_slow_drift_is_followed() -> None:
    fhr = rate((60, 0)) + np.linspace(125, 160, 60 * 60 * FS)
    data = read(fhr)
    assert marks(data, *FALLS, "acceleration") == []
    assert all(abs(drawn(data, m) - (125 + 35 * m / 60)) < 6 for m in range(3, 58, 5))


@pytest.mark.parametrize(("before", "after"), [(120, 165), (165, 120)])
def test_the_slope_to_a_new_level_is_not_a_fall_or_a_rise(before: int, after: int) -> None:
    fhr = rate((60, 0), swing=2) + np.interp(np.arange(3600 * FS) / FS, [1500, 1590], [before, after])
    assert marks(read(fhr), *FALLS, "acceleration") == []


def test_a_real_fall_at_a_new_level_is_still_found() -> None:
    fhr = put(rate((25, 120), (35, 145)), 1500, 1560, -65)
    (fall,) = marks(read(fhr), *FALLS)
    assert fall["start"] == pytest.approx(1500, abs=11) and fall["end"] == pytest.approx(1560, abs=2)


def test_repeated_falls_do_not_become_the_baseline() -> None:
    # 100 seconds down and 80 seconds back, for the whole hour: more than half of the time is low.
    fhr = rate((60, 140))
    for start in range(20, 3500, 180):
        ramp = np.interp(np.arange(100 * FS), [0, 45 * FS, 60 * FS, 100 * FS], [0, -45, -45, 0])
        fhr[start * FS : (start + 100) * FS] += ramp
    data = read(fhr)
    assert all(abs(drawn(data, m) - 140) < 5 for m in range(2, 59))


def test_the_table_and_the_drawn_line_agree() -> None:
    data = read(rate((22, 120), (38, 145)))
    line = data["trace"]["baseline"]
    for k, column in enumerate(data["columns"]):
        assert column["baseline"] == pytest.approx(float(np.median(line[60 * k : 60 * (k + 1)])), abs=0.6)
    assert data["hour"]["baseline_low"] == pytest.approx(120, abs=1)
    assert data["hour"]["baseline_high"] == pytest.approx(145, abs=1)


def test_a_column_that_is_all_fall_has_no_baseline() -> None:
    # Restless and low for 12 minutes: not a level, so the line stays up, but nobody can see it there.
    seconds = np.arange(12 * 60 * FS) / FS
    fhr = rate((60, 140))
    fhr[29 * 60 * FS : 41 * 60 * FS] = 85 + 22 * np.sin(2 * np.pi * seconds / 60)
    column = read(fhr)["columns"][3]
    assert column["baseline"] is None and column["baseline_note"] == "not visible" and column["variability"] is None
    assert column["baseline_range"] is None


# ---- 2. falls


def test_neighbouring_falls_without_a_true_return_are_one() -> None:
    fhr = put(put(rate((60, 140)), 1000, 1100, -40), 1130, 1230, -40)
    fhr = put(fhr, 1100, 1130, -10)  # comes up to 130 only
    data = read(fhr)
    (fall,) = marks(data, *FALLS)
    assert fall["seconds"] > 180 and (fall["start"], fall["end"]) == (1000, 1230)
    assert data["hour"]["prolonged"] == 1 and "possible_prolonged" not in data


def test_a_true_return_keeps_two_falls_apart() -> None:
    fhr = put(put(rate((60, 140)), 1000, 1100, -40), 1130, 1230, -40)
    assert len(marks(read(fhr), *FALLS)) == 2


def test_a_moment_at_the_baseline_is_not_a_return() -> None:
    fhr = put(put(rate((60, 140), swing=1), 1000, 1100, -40), 1106, 1230, -40)
    (fall,) = marks(read(fhr), *FALLS)
    assert (fall["start"], fall["end"]) == (1000, 1230)


def test_a_minute_near_the_baseline_keeps_two_falls_apart() -> None:
    fhr = put(put(rate((60, 140)), 1000, 1100, -40), 1170, 1270, -40)
    assert len(marks(read(put(fhr, 1100, 1170, -10)), *FALLS)) == 2


def test_missing_signal_is_not_a_return() -> None:
    fhr = put(rate((60, 140)), 1000, 1230, -40)
    fhr[1100 * FS : 1130 * FS] = 0
    (fall,) = marks(read(fhr), *FALLS)
    assert (fall["start"], fall["end"]) == (1000, 1230)


@pytest.mark.parametrize(("seconds", "count"), [(178, 0), (184, 1)])
def test_prolonged_is_longer_than_three_minutes(seconds: int, count: int) -> None:
    data = read(put(rate((60, 140)), 1000, 1000 + seconds, -40))
    assert data["hour"]["prolonged"] == count and data["hour"]["decelerations"] == 1


def slow_fall(fhr: np.ndarray, lowest: float) -> np.ndarray:
    """A fall of 40 bpm that takes 60 seconds down and 40 seconds back."""
    seconds = np.arange(fhr.size) / FS
    return fhr + np.interp(seconds, [lowest - 60, lowest, lowest + 40], [0, -40, 0])


def _curve(*points: tuple[float, float], swing: float = 1) -> np.ndarray:
    """An hour at 140 with a change that goes through these (second, bpm) points."""
    return rate((60, 140), swing=swing) + np.interp(np.arange(3600 * FS) / FS, *zip(*points, strict=True))


def test_a_quick_deep_fall_counts_from_leaving_the_baseline_to_the_return() -> None:
    fhr = _curve((1000, 0), (1015, -12), (1020, -50), (1024, -50), (1030, -12), (1045, 0))
    (fall,) = marks(read(fhr), *FALLS)
    assert fall["start"] == pytest.approx(1006, abs=2) and fall["end"] == pytest.approx(1039, abs=2)
    assert fall["seconds"] == pytest.approx(33, abs=3) and fall["lowest"] == pytest.approx(90, abs=2)


def test_a_fall_that_is_short_in_total_does_not_count() -> None:
    assert not marks(read(_curve((1000, 0), (1005, -40), (1007, -40), (1012, 0))), *FALLS)


def test_a_fall_that_does_not_reach_15_below_does_not_count() -> None:
    assert not marks(read(_curve((1000, 0), (1010, -13), (1040, -13), (1050, 0), swing=0.5)), *FALLS)


@pytest.mark.parametrize("samples", [1, 3, 5])
def test_spikes_are_no_fall_and_do_not_set_the_lowest_rate(samples: int) -> None:
    fhr = rate((60, 140), swing=6)
    for start in range(100, 3500, 9):
        fhr[start * FS : start * FS + samples] -= 60
    assert not marks(read(fhr), *FALLS)
    fhr = put(rate((60, 140), swing=0), 1000, 1060, -30)
    fhr[1030 * FS] = 50
    assert [m["lowest"] for m in marks(read(fhr), *FALLS)] == [110]


@pytest.mark.parametrize("seconds", [4, 8, 14])
def test_a_jump_of_the_signal_and_back_is_no_fall(seconds: int) -> None:
    fhr = _curve((990, 0), (995, -8), (1025, -8), (1030, 0))
    fhr[1000 * FS : (1000 + seconds) * FS] = 70
    assert not marks(read(fhr), *FALLS)


def test_a_slow_return_is_searched_for_one_minute() -> None:
    (fall,) = marks(read(_curve((1000, 0), (1010, -40), (1040, -40), (1045, -13), (1105, -8), (1130, -8), (1135, 0))), *FALLS)
    assert 1090 < fall["end"] <= 1106


def test_the_alert_has_the_same_length_as_the_mark() -> None:
    data = read(_curve((1000, 0), (1030, -40), (1170, -40), (1200, 0)))
    (fall,), (alert,) = marks(data, *FALLS), [a for a in data["alerts"] if a["kind"] == "fall_3"]
    assert (fall["start"], fall["end"], fall["seconds"]) == (alert["start"], alert["end"], alert["seconds"])


# One contraction every 5 minutes. The second one lasts from 1200 to 1280, with its peak at 1240.
@pytest.mark.parametrize(("lowest", "lag"), [(1240, 0), (1275, 35), (1215, -25), (1450, None)])
def test_a_fall_is_timed_against_its_own_contraction(lowest: float, lag: int | None) -> None:
    (fall,) = marks(read(slow_fall(rate((60, 140), swing=1), lowest), bells(range(300, 3500, 300))), *FALLS)
    assert fall["lag"] == (None if lag is None else pytest.approx(lag, abs=3))


def test_a_fall_has_its_length_lowest_rate_and_depth() -> None:
    (fall,) = marks(read(put(rate((60, 140), swing=0), 1000, 1060, -40)), *FALLS)
    assert (fall["seconds"], fall["lowest"], fall["depth"]) == (60, 100, 40)
    assert set(fall) == {"start", "end", "kind", "seconds", "lowest", "depth", "lag"}


def test_without_a_contraction_signal_the_timing_is_not_clear() -> None:
    data = read(slow_fall(rate((60, 140), swing=1), 1275))
    assert [m["lag"] for m in marks(data, *FALLS)] == [None] and data["hour"]["decelerations"] == 1


def test_a_contraction_that_may_be_several_gives_no_timing() -> None:
    uc = np.maximum(bells(start for start in range(60, 3500, 240) if start != 1500), bells([1470], length=230))
    (fall,) = marks(read(slow_fall(rate((60, 140), swing=1), 1590), uc), *FALLS)
    assert fall["lag"] is None


@pytest.mark.parametrize(("first", "last", "near"), [(1060, 1100, True), (980, 1000, True), (1020, 1040, True), (1020, 1030, False), (1090, 1130, False)])
def test_a_fall_that_touches_a_gap_is_marked_and_still_counted(first: int, last: int, near: bool) -> None:
    fhr = put(rate((60, 140)), 1000, 1060, -40)
    fhr[first * FS : last * FS] = 0
    data = read(fhr)
    assert [m.get("near_gap", False) for m in marks(data, *FALLS)] == [near]
    assert data["hour"]["decelerations"] == 1 and data["hour"]["near_gap"] == int(near)


def test_an_alert_about_a_fall_beside_a_gap_says_so() -> None:
    fhr = put(rate((60, 140)), 1000, 1250, -40)
    assert "near_gap" not in read(fhr)["alerts"][0]
    fhr[1250 * FS : 1290 * FS] = 0
    (alert,) = [a for a in read(fhr)["alerts"] if a["kind"] == "fall_3"]
    assert alert["near_gap"] is True


def test_the_measuring_code_names_no_type() -> None:
    for name in ("measure.py", "hour.py", "open_file.py"):
        text = (repo_root() / "viewer" / name).read_text()
        assert not [word for word in ('"early"', '"late"', '"variable"', '"unclear"') if word in text], name


def test_an_acceleration_is_shorter_than_ten_minutes() -> None:
    data = read(put(rate((60, 140)), 1000, 1040, 25))
    assert [(m["start"], m["end"]) for m in marks(data, "acceleration")] == [(1000, 1040)]


# ---- 3. contractions


@pytest.mark.parametrize("drift", [0, 40, -40])
def test_contractions_are_found_on_a_tone_that_drifts(drift: float) -> None:
    starts = list(range(60, 3500, 240))
    data = read(rate((60, 140)), bells(starts, tone=50, height=30, drift=drift))
    found = marks(data, "contraction")
    assert len(found) == len(starts) == data["hour"]["contractions"]
    assert all(start <= mark["start"] and mark["end"] <= start + 82 for start, mark in zip(starts, found, strict=True))


def test_a_step_in_the_tone_is_not_a_contraction() -> None:
    uc = bells(range(60, 3500, 240))
    uc[1700 * FS :] += 30
    data = read(rate((60, 140)), uc)
    assert data["hour"]["contractions"] == 15 and not any(m.get("check") for m in data["marks"])


def test_two_contractions_that_touch_are_split() -> None:
    uc = bells([600, 670, 1200, 1800, 2400, 3000])
    found = marks(read(rate((60, 140)), uc), "contraction")
    assert len(found) == 6 and max(m["end"] - m["start"] for m in found) <= 120


def test_one_over_two_minutes_is_drawn_with_check() -> None:
    uc = np.maximum(bells(start for start in range(60, 3500, 240) if start != 1500), bells([1470], length=230))
    found = marks(read(rate((60, 140)), uc), "contraction")
    (long,) = [m for m in found if m["end"] - m["start"] > 120]
    assert long["check"] is True and [m for m in found if m.get("check")] == [long]


def test_contractions_that_cannot_be_separated_get_no_count_and_no_timing() -> None:
    uc = bells(range(1260, 3500, 240))
    for start in (30, 230, 430, 630, 830, 1030):  # long waves that never rest
        uc += np.where((np.arange(uc.size) / FS >= start) & (np.arange(uc.size) / FS < start + 190), 45, 0)
    data = read(slow_fall(rate((60, 140), swing=1), 700), uc)
    assert [c["contractions_note"] for c in data["columns"][:2]] == ["cannot separate contractions"] * 2
    assert [c["contractions"] for c in data["columns"][:2]] == [None, None]
    assert data["columns"][3]["contractions"] in (2, 3)
    assert data["hour"]["contractions"] is None and data["hour"]["contractions_note"] == "cannot separate contractions"
    assert not [m for m in marks(data, "contraction") if m["start"] < 1200]
    assert [m["lag"] for m in marks(data, *FALLS)] == [None]


# ---- 4. alerts


def test_45_minutes_at_140_then_15_at_70_gives_a_clear_alert() -> None:
    data = read(rate((45, 140), (15, 70)))
    (alert,) = [a for a in data["alerts"] if a["kind"] == "slow"]
    assert alert["start"] == pytest.approx(2700, abs=45) and alert["end"] == 3600
    assert data["columns"][-1]["baseline_range"] == "outside, low"
    assert data["hour"]["baseline_range"] == "outside, low"


def test_an_ordinary_hour_has_no_alert() -> None:
    data = read(rate((60, 140)), bells(range(60, 3500, 240)))
    assert data["alerts"] == [] and data["not_checked"] == []


@pytest.mark.parametrize(("bpm", "minutes", "found"), [(170, 12, ["fast"]), (170, 8, []), (90, 12, ["slow"])])
def test_fast_and_slow_need_more_than_ten_minutes(bpm: int, minutes: int, found: list) -> None:
    data = read(rate((30, 140), (minutes, bpm), (30 - minutes, 140)))
    assert [kind for kind in alerts(data) if kind in ("fast", "slow")] == found


@pytest.mark.parametrize(("seconds", "found"), [(140, []), (170, ["fall_near"]), (200, ["fall_3"]), (290, ["fall_3"]), (330, ["fall_5"])])
def test_a_long_fall_is_listed_once(seconds: int, found: list) -> None:
    data = read(put(rate((60, 140), swing=6), 1000, 1000 + seconds, -40))
    assert [kind for kind in alerts(data) if kind.startswith("fall")] == found
    if found:
        alert = next(a for a in data["alerts"] if a["kind"] == found[0])
        assert alert["end"] - alert["start"] == pytest.approx(seconds, abs=3) and alert["lowest"] == pytest.approx(94, abs=1)


def test_variability_uses_the_durations_of_figo() -> None:
    assert "variability_low" in alerts(read(rate((60, 140), swing=1)))
    mixed = np.r_[rate((45, 140), swing=1), rate((15, 140), swing=6)]
    assert "variability_low" not in alerts(read(mixed))
    assert "variability_high" in alerts(read(np.r_[rate((25, 140), swing=6), rate((35, 140), swing=16)]))
    assert "variability_high" not in alerts(read(np.r_[rate((35, 140), swing=6), rate((25, 140), swing=16)]))


LOW = ("variability_low", "variability_30", "variability_columns")


def low(data: dict) -> list[dict]:
    return [alert for alert in data["alerts"] if alert["kind"] in LOW]


def shallow(data: dict) -> list[dict]:
    return marks(data, "shallow")


def dips(depth: float, every: int = 180, length: int = 60, swing: float = 1.8) -> np.ndarray:
    """An hour with smooth falls of ``length`` seconds."""
    seconds = np.arange(3600 * FS) / FS
    fhr = rate((60, 140), swing=swing)
    for start in range(90, 3500, every):
        inside = (seconds >= start) & (seconds < start + length)
        fhr[inside] -= depth * np.sin(np.pi * (seconds[inside] - start) / length)
    return fhr


def test_40_minutes_of_low_variability_give_the_nice_alert() -> None:
    (alert,) = low(read(np.r_[rate((40, 140), swing=1), rate((20, 140), swing=6)]))
    assert alert["kind"] == "variability_30" and (alert["start"], alert["end"]) == (0, 2400)


@pytest.mark.parametrize(("minutes", "kind"), [(28, None), (31, "variability_30"), (49, "variability_30"), (52, "variability_low")])
def test_the_length_of_low_variability_decides_between_nice_and_figo(minutes: int, kind: str | None) -> None:
    data = read(np.r_[rate((minutes, 140), swing=1), rate((60 - minutes, 140), swing=6)])
    assert [alert["kind"] for alert in low(data)] == ([kind] if kind else [])


def test_an_hour_of_low_variability_with_shallow_falls_gives_an_alert_and_marks_them() -> None:
    data = read(dips(13))
    assert [alert["kind"] for alert in low(data)] == ["variability_low"]
    assert len(shallow(data)) == data["hour"]["shallow"] == low(data)[0]["shallow"] == 19
    assert data["hour"]["decelerations"] == 0 and all(10 <= m["depth"] <= 15 for m in shallow(data))
    assert data["hour"]["variability"] < 4


@pytest.mark.parametrize("fhr", [dips(13, swing=6), put(dips(13), 3400, 3440, 25), dips(8)])
def test_shallow_falls_need_low_variability_no_accelerations_and_10_bpm(fhr: np.ndarray) -> None:
    assert not shallow(read(fhr))


def test_deep_falls_do_not_hide_low_variability() -> None:
    data = read(dips(45, every=150, length=80, swing=1))
    assert [alert["kind"] for alert in low(data)] == ["variability_low"]
    assert data["hour"]["variability_range"] == "outside, low" and data["hour"]["decelerations"] > 20


def test_low_in_every_column_that_can_be_measured() -> None:
    fhr = rate((60, 140), swing=1)
    fhr[1200 * FS :] = 0
    fhr[600 * FS : 780 * FS] = rate((3, 140), swing=9)
    (alert,) = low(read(fhr))
    assert (alert["kind"], alert["count"]) == ("variability_columns", 2)
    fhr[600 * FS : 1200 * FS] = rate((10, 140), swing=6)
    assert not low(read(fhr))


def test_low_in_every_column_is_said_beside_the_nice_alert() -> None:
    minutes = [rate((1, 140), swing=6 if k % 10 in (1, 4, 7) and k < 38 else 1) for k in range(60)]
    assert [alert["kind"] for alert in low(read(np.concatenate(minutes)))] == ["variability_30", "variability_columns"]


def test_missing_signal_adds_nothing_to_the_length_of_low_variability() -> None:
    fhr = rate((60, 140), swing=1)
    fhr[1200 * FS : 2700 * FS] = 0
    alert = low(read(fhr))[0]
    assert (alert["kind"], alert["minutes"]) == ("variability_30", 35)


def test_what_has_no_variability_is_named_as_not_checked() -> None:
    fhr = rate((60, 140))
    fhr[1200 * FS : 1900 * FS] = 0
    parts = {row["check"]: row["parts"] for row in read(fhr, bells(range(60, 3500, 240)))["not_checked"]}
    assert parts == {"rate": [{"start": 1200, "end": 1800}], "variability": [{"start": 1200, "end": 1800}]}


def test_low_variability_inside_a_fall_counts_after_three_minutes() -> None:
    for swing, found in ((1, True), (6, False)):
        fhr = rate((60, 140), swing=6)
        fhr[1000 * FS : 1250 * FS] = rate((250 / 60, 95), swing=swing)
        assert ("variability_low_in_fall" in alerts(read(fhr))) == found


def test_too_many_contractions_by_the_rule_of_figo() -> None:
    fhr = rate((60, 140))
    assert "contractions" in alerts(read(fhr, bells(range(10, 3500, 95), length=70)))
    ten_minutes = [*range(10, 600, 95), *range(800, 3500, 240)]
    assert "contractions" not in alerts(read(fhr, bells(ten_minutes, length=70)))


def test_missing_signal_is_listed_and_the_other_checks_say_what_they_could_not_do() -> None:
    fhr = rate((60, 140))
    fhr[1200 * FS : 1900 * FS] = 0
    data = read(fhr)
    (alert,) = [a for a in data["alerts"] if a["kind"] == "missing"]
    assert (alert["start"], alert["end"]) == (1200, 1800)
    assert {part["check"] for part in data["not_checked"]} == {"contractions", "rate", "variability"}


# ---- 7. alerts, second round

EVERY_4 = list(range(120, 3500, 240))


def falling(starts, length: float = 40, change: float = -40, base: np.ndarray | None = None) -> np.ndarray:
    fhr = rate((60, 140), swing=6) if base is None else base
    for start in starts:
        fhr = put(fhr, start, start + length, change)
    return fhr


def of(data: dict, kind: str) -> list[dict]:
    return [alert for alert in data["alerts"] if alert["kind"] == kind]


def test_falls_with_more_than_half_of_the_contractions_are_repeated() -> None:
    (alert,) = of(read(falling([s + 20 for s in EVERY_4]), bells(EVERY_4)), "repeated")
    assert (alert["start"], alert["end"], alert["count"], alert["contractions"]) == (0, 3600, 15, 15)


def test_falls_with_a_third_of_the_contractions_are_not_repeated() -> None:
    assert not of(read(falling([s + 20 for s in EVERY_4[::3]]), bells(EVERY_4)), "repeated")


def test_repeated_falls_in_only_half_of_the_hour_are_found() -> None:
    (alert,) = of(read(falling([s + 20 for s in EVERY_4[7:]]), bells(EVERY_4)), "repeated")
    assert alert["end"] == 3600 and alert["end"] - alert["start"] >= 1800
    assert alert["count"] / alert["contractions"] > 0.5


def test_one_long_fall_over_several_contractions_is_not_repeated() -> None:
    assert not of(read(put(rate((60, 140), swing=6), 1500, 2050, -40), bells(range(120, 3500, 400))), "repeated")


def test_without_contractions_the_falls_of_each_30_minutes_are_a_plain_fact() -> None:
    data = read(falling([300, 900, 1500, 2500]))
    assert data["falls_in_30"] == [
        {"start": 0, "end": 1800, "falls": 3, "missing_minutes": 0},
        {"start": 1800, "end": 3600, "falls": 1, "missing_minutes": 0},
    ]
    assert not of(data, "repeated") and data["alerts"] == []


def test_the_plain_count_is_given_only_where_contractions_cannot_be_judged() -> None:
    uc = bells(EVERY_4)
    assert read(falling([300]), uc)["falls_in_30"] == []
    uc[2400 * FS : 3600 * FS] = 0
    assert [part["start"] for part in read(falling([300]), uc)["falls_in_30"]] == [1800]


def test_the_plain_count_says_how_much_heart_rate_is_missing() -> None:
    fhr = falling([300])
    fhr[1800 * FS : 2400 * FS] = 0
    assert [part["missing_minutes"] for part in read(fhr)["falls_in_30"]] == [0, 10]
    fhr[1800 * FS :] = 0
    assert [part["start"] for part in read(fhr)["falls_in_30"]] == [0]


def test_falls_that_take_more_than_half_of_ten_minutes() -> None:
    fhr = put(falling([1000, 1200, 1400], length=120), 1430, 1440, -20)
    (alert,) = of(read(fhr), "close")
    assert (alert["start"], alert["end"], alert["count"]) == (1000, 1520, 3)
    assert alert["seconds"] == pytest.approx(360, abs=6) and alert["lowest"] == pytest.approx(74, abs=2)


def test_falls_that_take_less_than_half_and_a_single_long_fall_are_not_close_together() -> None:
    assert not of(read(falling([1000, 1200, 1400], length=80)), "close")
    data = read(put(rate((60, 140), swing=6), 1000, 1400, -40))
    assert of(data, "fall_5") and not of(data, "close")


@pytest.mark.parametrize(("seconds", "found"), [(145, False), (150, True), (180, True), (181, False)])
def test_a_fall_just_under_three_minutes_is_near_the_limit(seconds: int, found: bool) -> None:
    flat = rate((60, 140), swing=0)
    near = of(read(put(flat, 1000, 1000 + seconds, -40)), "fall_near")
    assert [a["seconds"] for a in near] == ([seconds] if found else [])


@pytest.mark.parametrize(("start", "kind"), [(3200, "fall_5"), (3430, "fall_near"), (3500, "fall_open")])
def test_a_fall_that_has_not_recovered_at_the_end_says_so(start: int, kind: str) -> None:
    (alert,) = of(read(put(rate((60, 140), swing=0), start, 3600, -40)), kind)
    assert alert["unrecovered"] == "end" and alert["end"] == 3600


def test_a_fall_that_recovers_does_not_say_so() -> None:
    data = read(put(rate((60, 140), swing=0), 3200, 3560, -40))
    assert "unrecovered" not in of(data, "fall_5")[0]
    assert not of(read(put(rate((60, 140), swing=0), 3500, 3560, -40)), "fall_open")


def test_a_fall_into_missing_signal_names_the_signal() -> None:
    fhr = put(rate((60, 140), swing=0), 3000, 3400, -40)
    fhr[3400 * FS :] = 0
    assert of(read(fhr), "fall_5")[0]["unrecovered"] == "signal"


def test_long_falls_come_first_and_missing_signal_last() -> None:
    fhr = falling([700], length=160, base=put(put(rate((60, 140), swing=0), 1500, 1700, -40), 2400, 2800, -40))
    fhr[: 400 * FS] = 0
    kinds = alerts(read(fhr))
    assert [k for k in kinds if k.startswith("fall")] == ["fall_5", "fall_3", "fall_near"]
    assert kinds[0] == "fall_5" and kinds[-1] == "missing"


# ---- 8. grouping


def grouped(data: dict) -> dict:
    """The groups with the kinds in place of the positions."""
    kinds = alerts(data)
    lines = {name: [(kinds[line["main"]], [kinds[k] for k in line["details"]]) for line in data["alert_groups"][name]] for name in ("heart", "limit")}
    return lines | {"signal": [kinds[k] for k in data["alert_groups"]["signal"]]}


def test_alerts_about_the_same_minutes_become_one_line() -> None:
    fhr = falling([1000, 1200, 1400], length=160)
    groups = grouped(read(fhr))
    assert groups == {"heart": [("close", ["fall_near", "fall_near", "fall_near"])], "limit": [], "signal": []}


def test_a_fall_near_the_limit_elsewhere_keeps_its_own_group() -> None:
    fhr = put(put(rate((60, 140), swing=0), 600, 1000, -40), 2400, 2560, -40)
    fhr[1500 * FS : 1900 * FS] = 0
    assert grouped(read(fhr)) == {"heart": [("fall_5", ["variability_low_in_fall"]), ("variability_low", [])], "limit": [("fall_near", [])], "signal": ["missing"]}


def test_a_pattern_of_the_hour_is_never_hidden_behind_a_fall() -> None:
    starts = [s + 20 for s in EVERY_4]
    data = read(put(falling(starts), 1000, 1400, -40), bells(EVERY_4))
    assert "repeated" in [main for main, _details in grouped(data)["heart"]]


def test_every_alert_is_in_exactly_one_place() -> None:
    fhr = falling([700], length=160, base=put(put(rate((60, 140), swing=0), 1500, 1700, -40), 1800, 2300, -40))
    fhr[: 400 * FS] = 0
    data = read(fhr)
    groups = data["alert_groups"]
    places = [k for name in ("heart", "limit") for line in groups[name] for k in (line["main"], *line["details"])] + groups["signal"]
    assert sorted(places) == list(range(len(data["alerts"])))


def test_no_baseline_is_drawn_through_a_long_gap() -> None:
    fhr = rate((60, 140))
    fhr[1200 * FS : 2400 * FS] = 0
    line = read(fhr)["trace"]["baseline"]
    assert line[125:235] == [None] * 110 and None not in line[:120] and None not in line[241:]
