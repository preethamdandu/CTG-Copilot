"""The readings table of the website, and "cannot assess" where due. The rules are tested in test_measure.py."""

import numpy as np
import pytest

from ctg.config import load_config, repo_root
from ctg.figo import figo_category
from ctg.inputs5 import inputs5_summaries
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from tests.site_files import index, record, shown_ids
from viewer import hour

FS = 4
COUNTS = ("decelerations", "prolonged", "near_gap")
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


def test_the_table_does_not_use_the_measurements_of_v7() -> None:
    """The model used one value for the hour. On this recording the rate changes its level."""
    raw, end = _load("1305")
    _short, summary, _summary2 = inputs5_summaries(raw.fhr, raw.uc, raw.fs, end)
    hour_row = record("1305")["hour"]
    assert hour_row["baseline_low"] < summary["baseline_bpm"] < hour_row["baseline_high"]


@pytest.mark.parametrize("record_id", RECORDS)
def test_the_table_agrees_with_the_drawn_baseline(record_id: str) -> None:
    data = record(record_id)
    for k, column in enumerate(data["columns"]):
        if column["baseline"] is not None:
            line = [v for v in data["trace"]["baseline"][60 * k : 60 * (k + 1)] if v is not None]
            assert column["baseline"] == pytest.approx(float(np.median(line)), abs=1)


def test_every_count_in_every_file_equals_its_marks() -> None:
    names = {"accelerations": "acceleration", "contractions": "contraction", "decelerations": "fall"}
    for record_id in shown_ids():
        data = record(record_id)
        for column in [*data["columns"], data["hour"]]:
            first, last = (60 * (column[side] + 60) for side in ("from", "to"))
            for field, kind in names.items():
                marks = [m for m in data["marks"] if m["kind"] == kind and first <= m["start"] < last]
                assert column[field] in (None, len(marks)), (record_id, field)
            falls = [m for m in data["marks"] if m["kind"] == "fall" and first <= m["start"] < last]
            assert column["prolonged"] in (None, sum(m["seconds"] > 180 for m in falls))
            assert column["near_gap"] in (None, sum("near_gap" in m for m in falls))


def test_half_or_more_missing_means_cannot_assess() -> None:
    for lost, assessed in ((0.49, True), (0.5, False), (0.8, False)):
        fhr = _signal()
        fhr[: int(lost * 2400)] = 0
        data = _read(fhr)
        first = data["columns"][0]
        assert first["missing"] == pytest.approx(100 * lost, abs=0.1)
        for field in ("baseline", "variability", "accelerations", *COUNTS):
            assert (first[field] is not None) == assessed
        assert data["columns"][1]["baseline"] is not None


def test_an_empty_column_and_an_empty_hour() -> None:
    fhr = _signal()
    fhr[-2400:] = 0
    assert _read(fhr)["columns"][-1] | {"contractions": None} == {
        "from": -10, "to": 0, "missing": 100.0, "baseline": None, "variability": None, "accelerations": None,
        "decelerations": None, "prolonged": None, "near_gap": None, "shallow": None, "contractions": None,
        "contractions_note": None, "baseline_note": None,
        "baseline_range": None, "variability_range": None,
    }
    with pytest.raises(ValueError):
        _read(np.zeros(14400))


def test_minutes_that_were_never_recorded_count_as_missing() -> None:
    data = _read(_signal(minutes=35))
    assert [c["missing"] for c in data["columns"]] == [100.0, 100.0, 50.0, 0.0, 0.0, 0.0]
    assert [c["baseline"] is None for c in data["columns"]] == [True, True, True, False, False, False]
    assert data["trace"]["fhr"][: 25 * 60] == [None] * (25 * 60) and data["trace"]["baseline"][0] is None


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
    assert [c["decelerations"] for c in data["columns"]] == [1, 0, 0, 0, 0, 0] and data["hour"]["decelerations"] == 1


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


def test_no_contraction_over_two_minutes_is_drawn_without_check() -> None:
    long = [m for i in shown_ids() for m in record(i)["marks"] if m["kind"] == "contraction" and m["end"] - m["start"] > 121]
    assert long and all(m.get("check") for m in long)


def test_no_timing_and_no_count_where_contractions_cannot_be_separated() -> None:
    seen = 0
    for record_id in shown_ids():
        data = record(record_id)
        for column in data["columns"]:
            if column["contractions_note"]:
                seen += 1
                first, last = (60 * (column[side] + 60) for side in ("from", "to"))
                here = [m for m in data["marks"] if first <= m["start"] < last]
                assert column["contractions"] is None and all(m.get("lag") is None and m["kind"] != "contraction" for m in here)
    assert seen


def test_every_long_fall_has_an_alert_and_the_filters_follow_the_alerts() -> None:
    for row in index():
        data = record(row["record_id"])
        long = [m["start"] for m in data["marks"] if m["kind"] == "fall" and m["seconds"] > 180]
        assert long == sorted(a["start"] for a in data["alerts"] if a["kind"] in ("fall_3", "fall_5"))
        assert ("none" in row["filters"]) == (not any(data["alert_groups"][name] for name in ("first", "heart", "limit"))) and ("prolonged" in row["filters"]) == bool(long)


def test_the_second_stage_has_a_trace_and_no_reading() -> None:
    offered = [record(i)["second_stage"] for i in shown_ids() if record(i)["second_stage"]]
    assert offered and all(set(part) == {"fhr", "uc"} for part in offered)
    assert all(sum(v is not None for v in part["fhr"]) >= 58 for part in offered)
    assert all(record(row["record_id"])["second_stage"] is None for row in index() if not row["end_marked"])
