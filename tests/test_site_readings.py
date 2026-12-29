"""The readings table: the same numbers as ctg/, no new rule, and "cannot assess" where due."""

import numpy as np
import pytest

from ctg.config import load_config, repo_root
from ctg.features import count_accelerations
from ctg.figo import figo_category
from ctg.inputs5 import analysis_window, inputs5_summaries, short_window_fields
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from tests.site_files import record, shown_ids
from viewer import hour

FS = 4
KINDS = ("variable", "early", "late", "prolonged")
# Two ordinary ones, a baseline that sat on decelerations, a level change, an empty last column.
RECORDS = ["1004", "1417", "1127", "1047", "1218"]


def _signal(minutes: int = 60, bpm: float = 140.0) -> np.ndarray:
    seconds = np.arange(minutes * 60 * FS) / FS
    return bpm + 5 * np.sin(2 * np.pi * seconds / 15)


def _load(record_id: str):
    raw = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    return raw, stage_two_end_sample(raw.metadata, raw.fhr.size)


def _read(fhr: np.ndarray, uc: np.ndarray | None = None) -> dict:
    return hour.read_hour(fhr, uc, FS, fhr.size)


def test_there_are_six_ten_minute_columns_and_the_hour() -> None:
    data = _read(_signal())
    assert [(c["from"], c["to"]) for c in data["columns"]] == [(-60, -50), (-50, -40), (-40, -30), (-30, -20), (-20, -10), (-10, 0)]
    assert (data["hour"]["from"], data["hour"]["to"]) == (-60, 0)
    assert data["hour"]["baseline"] == pytest.approx(140, abs=0.5)
    assert data["hour"]["accelerations"] == 0 and data["hour"]["missing"] == 0


@pytest.mark.parametrize("record_id", RECORDS)
def test_the_hour_and_the_last_column_equal_the_inputs_of_v7(record_id: str) -> None:
    raw, end = _load(record_id)
    short, summary, summary2 = inputs5_summaries(raw.fhr, raw.uc, raw.fs, end)
    data = hour.read_hour(raw.fhr, raw.uc, raw.fs, end)
    whole, last = data["hour"], data["columns"][-1]
    assert whole["baseline"] == round(summary["baseline_bpm"], 1)
    assert whole["variability"] == round(summary["variability_bpm"], 1)
    for kind in KINDS:
        assert whole[kind] == summary[f"n_{kind}"]
    if whole["contractions"] is not None:
        assert whole["contractions"] == summary2["n_contractions_60min"]
    assert last["missing"] == round(100 * short["invalid_fraction"], 1)
    if last["baseline"] is not None:
        assert last["baseline"] == round(short["baseline_bpm"], 1)
        assert last["variability"] == round(short["variability_bpm"], 1)


@pytest.mark.parametrize("record_id", RECORDS)
def test_an_earlier_column_uses_the_same_function_as_the_last_one(record_id: str) -> None:
    raw, end = _load(record_id)
    data = hour.read_hour(raw.fhr, raw.uc, raw.fs, end)
    for back, column in enumerate(reversed(data["columns"])):
        if column["baseline"] is not None:
            fields = short_window_fields(raw.fhr, raw.uc, raw.fs, end - back * 600 * FS)
            assert column["baseline"] == round(fields["baseline_bpm"], 1)
            assert column["variability"] == round(fields["variability_bpm"], 1)


@pytest.mark.parametrize("record_id", RECORDS)
def test_marked_accelerations_are_the_ones_that_ctg_counts(record_id: str) -> None:
    raw, end = _load(record_id)
    window = analysis_window(raw.fhr, raw.uc, raw.fs, end)
    expected = count_accelerations(window.leveled, raw.fs, window.baseline_60min)
    data = hour.read_hour(raw.fhr, raw.uc, raw.fs, end)
    assert data["hour"]["accelerations"] == expected == sum(m["kind"] == "acceleration" for m in data["marks"])


def test_every_count_in_every_file_equals_its_marks() -> None:
    names = {"accelerations": "acceleration", "contractions": "contraction"} | {kind: kind for kind in KINDS}
    for record_id in shown_ids():
        data = record(record_id)
        for column in [*data["columns"], data["hour"]]:
            first, last = (60 * (column[side] + 60) for side in ("from", "to"))
            for field, kind in names.items():
                marks = [m for m in data["marks"] if m["kind"] == kind and first <= m["start"] < last]
                assert column[field] in (None, len(marks)), (record_id, field)


def test_half_or_more_missing_means_cannot_assess() -> None:
    for lost, assessed in ((0.49, True), (0.5, False), (0.8, False)):
        fhr = _signal()
        fhr[: int(lost * 2400)] = 0
        data = _read(fhr)
        first = data["columns"][0]
        assert first["missing"] == pytest.approx(100 * lost, abs=0.1)
        for field in ("baseline", "variability", "accelerations", *KINDS):
            assert (first[field] is not None) == assessed
        assert data["columns"][1]["baseline"] is not None


def test_an_empty_column_and_an_empty_hour() -> None:
    fhr = _signal()
    fhr[-2400:] = 0
    assert _read(fhr)["columns"][-1] | {"contractions": None} == {
        "from": -10, "to": 0, "missing": 100.0, "baseline": None, "variability": None, "accelerations": None,
        "variable": None, "early": None, "late": None, "prolonged": None, "contractions": None,
        "baseline_range": None, "variability_range": None,
    }
    with pytest.raises(ValueError):
        _read(np.zeros(14400))


def test_minutes_that_were_never_recorded_count_as_missing() -> None:
    data = _read(_signal(minutes=35))
    assert [c["missing"] for c in data["columns"]] == [100.0, 100.0, 50.0, 0.0, 0.0, 0.0]
    assert [c["baseline"] is None for c in data["columns"]] == [True, True, True, False, False, False]
    assert len(data["trace"]["fhr"]) == 35 * 60


def test_contractions_need_their_own_signal() -> None:
    seconds = np.arange(14400) / FS
    uc = 10 + 40 * np.clip(np.sin(2 * np.pi * seconds / 180), 0, None)
    good = _read(_signal(), uc)
    assert good["columns"][2]["contractions"] in (3, 4) and good["hour"]["contractions"] == 20
    uc[:2400] = 7.0
    flat = _read(_signal(), uc)
    assert flat["columns"][0]["contractions"] is None and flat["columns"][0]["baseline"] is not None
    assert all(c["contractions"] is None for c in _read(_signal(), None)["columns"])


def test_a_mark_belongs_to_the_column_in_which_it_starts() -> None:
    fhr = _signal()
    start = 2400 - 20 * FS
    fhr[start : start + 40 * FS] = 105
    data = _read(fhr)
    assert [c["variable"] for c in data["columns"]] == [1, 0, 0, 0, 0, 0] and data["hour"]["variable"] == 1


@pytest.mark.parametrize(
    ("bpm", "word"), [(109.9, "outside, low"), (110.0, "inside"), (160.0, "inside"), (160.1, "outside, high")]
)
def test_the_baseline_range_is_the_one_in_ctg(bpm: float, word: str) -> None:
    assert hour.normal_range("baseline", bpm) == word
    assert (figo_category(bpm, 10.0) == "normal") == (word == "inside")


@pytest.mark.parametrize(
    ("bpm", "word"), [(4.9, "outside, low"), (5.0, "inside"), (25.0, "inside"), (25.1, "outside, high")]
)
def test_the_variability_range_is_the_one_in_ctg(bpm: float, word: str) -> None:
    assert hour.normal_range("variability", bpm) == word
    assert (figo_category(140.0, bpm) == "normal") == (word == "inside")


def _header(record_id: str) -> dict[str, str]:
    """The header lines as text, read without the project's parser."""
    path = repo_root() / load_config()["data"]["raw_dir"] / f"{record_id}.hea"
    lines = [line[1:].rsplit(maxsplit=1) for line in path.read_text().splitlines() if line.startswith("#") and not line.startswith("#-")]
    return {parts[0]: parts[1] for parts in lines if len(parts) == 2}


HEADER_NAMES = {
    "background": {
        "gestation_weeks": "Gest. weeks", "age": "Age", "parity": "Parity", "diabetes": "Diabetes", "hypertension": "Hypertension",
        "preeclampsia": "Preeclampsia", "fever": "Pyrexia", "meconium": "Meconium", "induced": "Induced",
    },
    "outcome": {
        "cord_ph": "pH", "base_deficit": "BDecf", "apgar1": "Apgar1", "apgar5": "Apgar5", "birth_weight_g": "Weight(g)", "delivery": "Deliv. type",
    },
}


def test_background_and_outcome_equal_the_public_headers() -> None:
    missing = 0
    for record_id in set(shown_ids()) - {"1382", "1165"}:
        header, data = _header(record_id), record(record_id)
        for part, names in HEADER_NAMES.items():
            assert set(data[part]) == set(names)
            for name, key in names.items():
                shown, written = data[part][name], header[key]
                if written == "NaN":
                    assert shown is None
                    missing += 1
                elif name in ("diabetes", "hypertension", "preeclampsia", "fever", "meconium", "induced"):
                    assert shown is {"0": False, "1": True}[written]
                elif name == "delivery":
                    assert shown == {"1": "vaginal", "2": "cesarean"}[written]
                else:
                    assert shown == float(written)
    assert missing > 0


def test_missing_header_values_become_none() -> None:
    from viewer.header import background, outcome

    assert set(background({}).values()) == set(outcome({}).values()) == {None}
    assert background({"age": -1, "parity": float("nan"), "diabetes": "x"}) == background({})
    assert outcome({"bdecf": -1.48})["base_deficit"] == -1.48


def test_no_development_header_has_the_mothers_pulse_oxytocin_or_an_epidural() -> None:
    for record_id in (repo_root() / "evals" / "splits" / "dev_record_ids.txt").read_text().split():
        path = repo_root() / load_config()["data"]["raw_dir"] / f"{record_id}.hea"
        lines = path.read_text().splitlines()
        assert [line.split()[-1] for line in lines[1:3]] == ["FHR", "UC"] and lines[0].split()[1] == "2"
        text = path.read_text().lower()
        assert not any(word in text for word in ("oxytocin", "syntocinon", "epidural", "analg", "anaesth", "pulse", "mhr"))


# "Possible prolonged": a display check by this site, not a rule of FIGO or ctg/.


def _falls(*parts: tuple[float, float]) -> np.ndarray:
    """140 bpm with falls to 105 bpm. Each part is (start, end) in seconds of the hour."""
    fhr = _signal()
    for start, end in parts:
        fhr[int(start * FS) : int(end * FS)] = 105
    return fhr


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ([(1000, 1100), (1010 + 100, 1210)], [(1000, 1210)]),  # 10 s of recovery, 210 s together
        ([(1000, 1100), (1115, 1200)], [(1000, 1200)]),  # exactly 15 s is still brief
        ([(1000, 1100), (1116, 1200)], []),  # 16 s is not
        ([(1000, 1080), (1090, 1180)], []),  # 180 s together is not over 3 minutes
        ([(1000, 1070), (1080, 1140), (1150, 1210)], [(1000, 1210)]),  # three in a row
        ([(1000, 1170)], []),  # one alone
        ([(1000, 1200), (1210, 1300)], []),  # already counted as prolonged
        ([(600, 700), (710, 810), (2000, 2100), (2110, 2210)], [(600, 810), (2000, 2210)]),
    ],
)
def test_neighbours_with_brief_recoveries_are_flagged(parts: list, expected: list) -> None:
    data = _read(_falls(*parts))
    assert [(p["start"], p["end"]) for p in data["possible_prolonged"]] == expected
    if expected:
        assert data["hour"]["prolonged"] == 0  # the count itself stays that of ctg/


def test_the_flag_uses_one_fixed_gap_and_the_limit_in_ctg() -> None:
    from ctg.features import MIN_EVENT_SECONDS
    from ctg.window import INPUTS4_PROLONGED_SECONDS

    assert hour.MAX_RECOVERY_SECONDS == 15 == MIN_EVENT_SECONDS
    assert INPUTS4_PROLONGED_SECONDS == 180


def test_record_1488_is_flagged_where_the_long_low_part_is() -> None:
    parts = record("1488")["possible_prolonged"]
    assert any(p["start"] <= 60 * 44.2 and p["end"] >= 60 * 50.4 for p in parts)


def test_every_saved_flag_joins_neighbours_and_no_counted_prolonged_one() -> None:
    for record_id in shown_ids():
        data = record(record_id)
        for part in data["possible_prolonged"]:
            inside = [m for m in data["marks"] if m["kind"] in KINDS and part["start"] <= m["start"] < part["end"]]
            assert len(inside) >= 2 and all(m["kind"] != "prolonged" for m in inside)
            assert part["end"] - part["start"] > 180
