"""Read a visitor's own recording. Runs in the browser (Pyodide), so only numpy and ctg/ are used.

Accepts a CSV file (time in seconds, heart rate in bpm, contractions) or a PhysioNet .hea and
.dat pair in format 16. Messages never repeat a file name or text from the file.
Research only, not for clinical use.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from ctg.preprocess import MIN_VALID_FRACTION
from ctg.window import INPUTS4_MINUTES, stage_two_end_sample
from viewer.display import read_recording, read_so_far
from viewer.hour import signal_share

MIN_MINUTES = 20  # a limit of this site, not of a guideline
MAX_RATE = 20  # samples per second
MISSING = -32768  # format 16
RATE_NAMES = {"fhr", "hr", "heart rate", "fetal heart rate", "foetal heart rate", "bpm"}
TIME_NAMES = {"time", "t", "seconds", "sec", "s", "elapsed time"}
UC_NAMES = {"uc", "toco", "contractions", "contraction", "uterine contractions", "uterine activity"}


class Refused(ValueError):
    """The file cannot be used. The message says why, in words for the visitor."""


@dataclass(frozen=True)
class Signal:
    fs: float
    fhr: np.ndarray
    uc: np.ndarray
    stage_two: int | None = None  # sample where the second stage starts, if the file marks it


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


# ---- CSV


def _number(cell: str, comma: bool) -> float:
    cell = cell.strip()
    if not cell or cell.lower() in {"nan", "na", "null"}:
        return np.nan
    value = float(cell.replace(",", ".") if comma else cell)
    return value if np.isfinite(value) else np.nan


def _is_number(cell: str, comma: bool) -> bool:
    try:
        _number(cell, comma)
    except ValueError:
        return False
    return True


def _columns(names: list[str]) -> tuple[int, int, int]:
    """Positions of time, heart rate and contractions. Checks the units written in the names."""
    found: dict[str, list[tuple[int, str]]] = {"time": [], "rate": [], "uc": []}
    for position, name in enumerate(names):
        match = re.fullmatch(r"\s*([^(\[]*?)\s*(?:[(\[]\s*(.*?)\s*[)\]])?\s*", name.lower().replace("_", " "))
        word, unit = (match[1], match[2] or "") if match else ("", "")
        for kind, known in (("time", TIME_NAMES), ("rate", RATE_NAMES), ("uc", UC_NAMES)):
            if word in known:
                found[kind].append((position, unit))
    if any(len(some) != 1 for some in found.values()):
        raise Refused(
            "The column names were not recognised. Name exactly one column each: time, heart rate, contractions."
        )
    if found["time"][0][1] not in {"", "s", "sec", "seconds"}:
        raise Refused("The time column must be in seconds.")
    if found["rate"][0][1] not in {"", "bpm", "beats/min", "beats per minute", "/min", "1/min"}:
        raise Refused("The heart rate must be in beats per minute (bpm).")
    return found["time"][0][0], found["rate"][0][0], found["uc"][0][0]


def _sampling_rate(time: np.ndarray) -> float:
    if time.size < 2:
        raise Refused(f"The recording is too short. It needs at least {MIN_MINUTES} minutes.")
    if not np.isfinite(time).all():
        raise Refused(f"The time is missing in data row {int(np.flatnonzero(~np.isfinite(time))[0]) + 1}.")
    steps = np.diff(time)
    step = float(np.median(steps))
    if step <= 0:
        raise Refused("The time must increase from row to row.")
    if step >= 40:
        raise Refused("The time looks like milliseconds. It must be in seconds.")
    if step > 1.001:
        raise Refused("There are too few points. The file needs at least one row once per second.")
    if step < 0.999 / MAX_RATE:
        raise Refused(f"The time looks like minutes, or there are more than {MAX_RATE} rows per second. It must be in seconds.")
    if np.any(np.abs(steps - step) > 0.25 * step):
        raise Refused("The rows are not evenly spaced in time. Keep a row for missing signal and leave its cells empty.")
    rate = (time.size - 1) / float(time[-1] - time[0])
    if abs(rate - round(rate)) > 0.01 * rate:
        raise Refused("The file needs a whole number of rows per second, such as 1, 2 or 4.")
    return float(round(rate))


def read_csv(text: str) -> Signal:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise Refused("The file is empty.")
    separator = next((mark for mark in (";", "\t", ",") if mark in lines[0]), ",")
    comma = separator != ","
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=separator))
    named = not all(_is_number(cell, comma) for cell in rows[0])
    if len(rows[0]) < 3:
        raise Refused("The file needs three columns: time, heart rate and contractions.")
    if not named and len(rows[0]) != 3:
        raise Refused("A file with more than three columns needs column names in the first row.")
    places = _columns(rows[0]) if named else (0, 1, 2)
    values = np.full((len(rows) - named, 3), np.nan)
    for number, row in enumerate(rows[int(named) :]):
        try:
            values[number] = [_number(row[place], comma) for place in places]
        except (ValueError, IndexError):
            raise Refused(f"Three numbers were expected in row {number + named + 1} of the file.") from None
    return Signal(_sampling_rate(values[:, 0]), values[:, 1], values[:, 2])


# ---- PhysioNet


def _stage_two(header: str) -> object:
    match = re.search(r"^#\s*Pos\. II\.st\.\s+(-?\d+)\s*$", header, re.MULTILINE)
    return int(match[1]) if match else None


def _channel(line: str) -> tuple[str, float, float, str, str]:
    """File name, gain, baseline, unit and signal name of one signal line."""
    parts = line.split(maxsplit=8)
    if len(parts) < 9:
        raise Refused("The .hea header has no complete description of its signals.")
    if parts[1] != "16":
        raise Refused("Only PhysioNet format 16 can be read here.")
    match = re.fullmatch(r"([\d.]+)(?:\((-?\d+)\))?(?:/(\S+))?", parts[2])
    if not match or not float(match[1]):
        raise Refused("The .hea header has no scale for a signal.")
    zero = float(match[2] if match[2] is not None else parts[4])
    return parts[0], float(match[1]), zero, (match[3] or "").lower(), parts[8].strip().upper()


def read_physionet(header: str, data: bytes, data_name: str | None = None) -> Signal:
    lines = [line for line in header.splitlines() if line.strip() and not line.startswith("#")]
    first = re.fullmatch(r"\S+\s+(\d+)\s+(\d+(?:\.\d+)?)\s+(\d+)(?:\s.*)?", lines[0]) if lines else None
    if not first:
        raise Refused("The .hea file is not a PhysioNet header.")
    count, fs, samples = int(first[1]), float(first[2]), int(first[3])
    if count < 1 or len(lines) < count + 1:
        raise Refused("The .hea header has no complete description of its signals.")
    channels = [_channel(line) for line in lines[1 : count + 1]]
    names = [channel[4] for channel in channels]
    if names.count("FHR") != 1 or names.count("UC") != 1:
        raise Refused("The header must name one FHR signal (heart rate) and one UC signal (contractions).")
    if len({channel[0] for channel in channels}) != 1:
        raise Refused("All signals must be in one .dat file.")
    if data_name is not None and channels[0][0] != data_name:
        raise Refused("The .hea file belongs to another .dat file.")
    if channels[names.index("FHR")][3] != "bpm":
        raise Refused("The heart rate must be in beats per minute (bpm).")
    if not (1 <= fs <= MAX_RATE and fs == int(fs)):
        raise Refused(f"The recording needs 1 to {MAX_RATE} points per second, in a whole number.")
    if len(data) != 2 * count * samples:
        raise Refused("The .dat file does not have the same size as the .hea file says.")
    digital = np.frombuffer(data, dtype="<i2").reshape(samples, count)

    def physical(name: str) -> np.ndarray:
        place = names.index(name)
        _file, gain, zero, _unit, _name = channels[place]
        raw = digital[:, place]
        return np.where(raw == MISSING, np.nan, (raw.astype(float) - zero) / gain)

    try:
        end = stage_two_end_sample({"pos_ii_stage_sample": _stage_two(header)}, samples)
    except ValueError:
        end = None
    return Signal(fs, physical("FHR"), physical("UC"), end)


# ---- both


def _check_signal(signal: Signal, end: int) -> None:
    if end / signal.fs < MIN_MINUTES * 60:
        where = " before the second stage" if signal.stage_two else ""
        raise Refused(f"The recording is too short. It needs at least {MIN_MINUTES} minutes{where}.")
    start = max(0, end - int(INPUTS4_MINUTES * 60 * signal.fs))
    rate = signal.fhr[start:end]
    rate = rate[np.isfinite(rate) & (rate != 0)]
    if rate.size:
        middle = float(np.median(rate))
        if middle < 0:
            raise Refused("The heart rate has negative values. It must be in beats per minute (bpm).")
        if middle < 5:
            raise Refused("The heart rate looks like beats per second. It must be in beats per minute (bpm).")
        if middle < 50:
            raise Refused("The heart rate is too low to be in beats per minute (bpm).")
        if middle > 240:
            raise Refused("The heart rate looks like milliseconds between beats. It must be in beats per minute (bpm).")
    if signal_share(signal.fhr, signal.fs, end) * INPUTS4_MINUTES * 60 * signal.fs <= MIN_VALID_FRACTION * (end - start):
        raise Refused("There is too little signal. The heart rate must be present in more than half of the hour that is read.")


def _read(files: Mapping[str, bytes]) -> Signal:
    kinds = [name.lower().rsplit(".", 1)[-1] for name in files]
    if not files or set(kinds) - {"csv", "hea", "dat"}:
        raise Refused("Choose one CSV file, or a PhysioNet .hea file together with its .dat file.")
    if len(set(kinds)) != len(kinds) or ("csv" in kinds and len(kinds) > 1):
        raise Refused("Choose the files of one recording only.")
    by_kind = dict(zip(kinds, files.items(), strict=True))
    if "csv" in by_kind:
        return read_csv(_text(bytes(by_kind["csv"][1])))
    if len(by_kind) != 2:
        raise Refused("A PhysioNet recording has two files. Choose both the .hea and the .dat file.")
    data_name, data = by_kind["dat"]
    return read_physionet(_text(bytes(by_kind["hea"][1])), bytes(data), data_name)


_opened: list[Signal] = []  # the recording on the page, for its replay. It is only in memory.


def so_far(minute: int) -> str:
    """The opened recording as it was after the first ``minute`` minutes of its hour."""
    (signal,) = _opened
    end = signal.stage_two or int(signal.fhr.size)
    return json.dumps(read_so_far(signal.fhr, signal.uc, signal.fs, end, int(minute)), allow_nan=False)


def open_recording(files: Mapping[str, bytes]) -> str:
    """The readings of one recording as JSON, with the fields of the saved recordings."""
    _opened.clear()
    signal = _read(files)
    end = signal.stage_two or int(signal.fhr.size)
    _check_signal(signal, end)
    _opened.append(signal)
    return json.dumps(read_recording(signal.fhr, signal.uc, signal.fs, signal.stage_two), allow_nan=False)


def answer(files: Mapping[str, bytes]) -> str:
    """For the page: the recording, or the reason why it was refused."""
    try:
        return open_recording(files)
    except Refused as error:
        return json.dumps({"refused": str(error)})
    except Exception as error:  # noqa: BLE001 - the page must never show a trace with file contents
        return json.dumps({"refused": f"This file could not be read ({type(error).__name__})."})
