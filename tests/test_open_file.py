"""Opening a visitor's recording: the same signals as wfdb, and a clear refusal of unusable files."""

import json
import subprocess
import sys

import numpy as np
import pytest

from ctg.config import load_config, repo_root
from ctg.load import load_record
from tests.site_files import record
from viewer import open_file

FIELDS = ("columns", "hour", "marks", "alerts", "alert_groups", "falls_in_30", "not_checked", "trace", "ends", "second_stage")
RAW = repo_root() / load_config()["data"]["raw_dir"]


def _csv(minutes: float = 60, fs: float = 4, bpm: float = 140, header: str = "time,heart rate,contractions\n", scale: float = 1) -> str:
    count = int(minutes * 60 * fs)
    rows = (f"{k / fs * scale:.6f},{bpm + (k % 40) / 10 * bpm / 140:.4f},{10 + 40 * ((k // 240) % 3 == 0)}" for k in range(count))
    return header + "\n".join(rows)


def _refused(*args: object) -> str:
    with pytest.raises(open_file.Refused) as error:
        open_file.open_recording(*args)
    return str(error.value)


@pytest.mark.parametrize("record_id", ["1004", "1036", "1218", "1417", "1488", "2007"])
def test_a_physionet_pair_gives_the_same_signals_as_wfdb(record_id: str) -> None:
    raw = load_record(RAW / record_id)
    signal = open_file.read_physionet((RAW / f"{record_id}.hea").read_text(), (RAW / f"{record_id}.dat").read_bytes())
    assert signal.fs == raw.fs
    assert np.array_equal(signal.fhr, raw.fhr, equal_nan=True) and np.array_equal(signal.uc, raw.uc, equal_nan=True)


def test_an_opened_pair_gives_the_same_readings_as_the_build() -> None:
    files = {"1417.hea": (RAW / "1417.hea").read_bytes(), "1417.dat": (RAW / "1417.dat").read_bytes()}
    data = json.loads(open_file.open_recording(files))
    saved = record("1417")
    assert {key: data[key] for key in FIELDS} == {
        key: saved[key] for key in FIELDS
    }
    assert data["ends"] == "the first stage" and set(data) == set(FIELDS)


def test_a_csv_gives_the_same_readings_as_the_same_signal_from_physionet() -> None:
    raw = load_record(RAW / "1417")
    end = 14400
    rows = "\n".join(f"{k / 4},{f},{u}" for k, (f, u) in enumerate(zip(raw.fhr[:end], raw.uc[:end], strict=True)))
    data = json.loads(open_file.open_recording({"a.csv": ("time,fhr,uc\n" + rows).encode()}))
    assert data["columns"] == record("1417")["columns"] and data["ends"] == "the recording"


@pytest.mark.parametrize("header", ["", "Time (s);FHR (bpm);TOCO\n", "seconds,heart_rate,uc\n"])
def test_common_csv_layouts_are_read(header: str) -> None:
    text = _csv(header=header)
    if ";" in header:
        first, rest = text.split("\n", 1)
        text = first + "\n" + rest.replace(",", ";").replace(".", ",")
    data = json.loads(open_file.open_recording({"a.csv": text.encode("utf-8-sig")}))
    assert data["hour"]["baseline"] == pytest.approx(142, abs=0.2) and data["hour"]["missing"] == 0


def test_named_columns_may_come_in_another_order() -> None:
    lines = _csv(header="").split("\n")
    swapped = ["uc,time,fhr", *(",".join((u, t, f)) for t, f, u in (line.split(",") for line in lines))]
    assert json.loads(open_file.open_recording({"a.csv": "\n".join(swapped).encode()}))["hour"]["baseline"] > 100


def test_empty_cells_and_zeros_are_missing_signal() -> None:
    lines = _csv(header="").split("\n")
    for k in range(2400):
        time, _rate, uc = lines[k].split(",")
        lines[k] = f"{time},{'' if k % 2 else 0},{uc}"
    assert json.loads(open_file.open_recording({"a.csv": "\n".join(lines).encode()}))["columns"][0]["missing"] == 100


@pytest.mark.parametrize(
    ("text", "words"),
    [
        (_csv(bpm=2.33), "beats per second"),
        (_csv(bpm=430), "milliseconds"),
        (_csv(bpm=20), "beats per minute"),
        (_csv(scale=1000), "milliseconds"),
        (_csv(scale=1 / 60), "minutes"),
        (_csv(header="time,fhr (hz),uc\n"), "beats per minute"),
        (_csv(minutes=19), "at least 20 minutes"),
        (_csv(header="a,b,c\n"), "column names"),
        ("time,fhr\n1,140\n2,140", "contractions"),
        ("hello", "three columns"),
        ("", "empty"),
        (_csv().replace("\n5.000000,", "\n5.900000,"), "evenly"),
        (_csv().replace("\n5.000000,", "\nfive,"), "row 22"),
        (_csv(fs=0.5), "once per second"),
    ],
)
def test_an_unusable_csv_is_refused_with_the_reason(text: str, words: str) -> None:
    assert words in _refused({"a.csv": text.encode()})


def test_too_little_signal_is_refused() -> None:
    lines = _csv(header="").split("\n")
    lost = [line if k % 200 < 90 else f"{line.split(',')[0]},0,5" for k, line in enumerate(lines)]
    assert "more than half" in _refused({"a.csv": "\n".join(lost).encode()})


def test_an_unusable_physionet_pair_is_refused_with_the_reason() -> None:
    hea, dat = (RAW / "1417.hea").read_text(), (RAW / "1417.dat").read_bytes()
    pair = lambda text, body=dat: {"1417.hea": text.encode(), "1417.dat": body}  # noqa: E731
    assert "both" in _refused({"1417.hea": hea.encode()}) and "both" in _refused({"1417.dat": dat})
    assert "same size" in _refused(pair(hea, dat[:-4]))
    assert "belongs to" in _refused({"1417.hea": hea.encode(), "1004.dat": dat})
    assert "beats per minute" in _refused(pair(hea.replace("/bpm", "/Hz")))
    assert "format 16" in _refused(pair(hea.replace("1417.dat 16", "1417.dat 212")))
    assert "FHR" in _refused(pair(hea.replace(" FHR", " ECG")))
    assert "header" in _refused(pair("not a header"))
    assert "CSV" in _refused({"trace.pdf": b"%PDF"})
    assert "one recording" in _refused({"a.csv": b"1", "b.csv": b"1"})


def test_a_missing_end_of_the_first_stage_uses_the_end_of_the_recording() -> None:
    hea = (RAW / "1417.hea").read_text().replace("#Pos. II.st.  14400", "#Pos. II.st.  -1")
    data = json.loads(open_file.open_recording({"1417.hea": hea.encode(), "1417.dat": (RAW / "1417.dat").read_bytes()}))
    assert data["ends"] == "the recording" and data["second_stage"] is None


def test_45_minutes_at_140_then_15_at_70_gives_a_clear_alert() -> None:
    first = _csv(minutes=45, header="").split("\n")
    rest = [f"{2700 + k / 4},{70 + k % 9},{10 + 40 * ((k // 240) % 3 == 0)}" for k in range(3600)]
    data = json.loads(open_file.open_recording({"a.csv": "\n".join([*first, *rest]).encode()}))
    (alert,) = [a for a in data["alerts"] if a["kind"] == "slow"]
    assert alert["start"] == pytest.approx(2700, abs=45) and alert["end"] == 3600


def test_a_refusal_never_repeats_the_file_name_or_header_text() -> None:
    text = _refused({"Jane Doe 1990.hea": b"Jane Doe", "Jane Doe 1990.dat": b""})
    assert "Jane" not in text


def test_the_reader_needs_only_what_pyodide_has() -> None:
    code = (
        "import sys, viewer.open_file; bad = {'pandas', 'wfdb', 'sklearn', 'scipy', 'agent', 'evals'} & set(sys.modules); assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], cwd=repo_root(), check=True)


def test_an_opened_recording_can_be_read_minute_by_minute() -> None:
    whole = json.loads(open_file.open_recording({"a.csv": _csv().encode()}))
    last = json.loads(open_file.so_far(60))
    assert last == {key: whole[key] for key in last}
    assert all(v is None for v in json.loads(open_file.so_far(45))["trace"]["fhr"][2700:])


def test_a_refused_file_leaves_nothing_to_replay() -> None:
    _refused({"a.csv": b""})
    with pytest.raises(ValueError):
        open_file.so_far(10)
