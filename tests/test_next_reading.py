"""Versions 3 and 5 are in viewer/, switched off."""

import json
import re

import numpy as np

from ctg.config import repo_root
from scripts import candidates, expert_versions
from scripts.invented_traces import invent
from viewer import display, hour, measure, next_reading, rises


def test_nothing_live_uses_it() -> None:
    root = repo_root()
    live = [*(root / "web").glob("*.js"), *(root / "web").glob("*.html"), *(root / "viewer").glob("*.py"), root / "scripts" / "build_demo.py"]
    off = {"next_reading.py", "rises.py"}
    users = [path.name for path in live if re.search(r"next_reading(?!_safety\.md)|\brises\.py|viewer\.rises|import .*\brises\b", path.read_text()) and path.name not in off]
    assert users == []


def test_loading_it_does_not_change_the_live_reading() -> None:
    assert hour.measure is measure and display.measure is measure and display.hour is hour
    trace = invent("hard", 1, 5)
    before = display.read_hour(trace.fhr, trace.uc, trace.fs, trace.fhr.size)
    new = next_reading.read_hour(trace.fhr, trace.uc, trace.fs, trace.fhr.size)
    assert display.read_hour(trace.fhr, trace.uc, trace.fs, trace.fhr.size) == before
    assert new.keys() == before.keys() and new["trace"]["baseline"] != before["trace"]["baseline"]
    contractions = [[m for m in data["marks"] if m["kind"] == "contraction"] for data in (before, new)]
    assert contractions[0] == contractions[1]
    json.dumps(new, allow_nan=False)


def test_its_settings_are_the_ones_chosen_on_all_recordings() -> None:
    chosen = json.loads(expert_versions.OUT.read_text())["3"]["chosen_on_all"]
    assert chosen == [expert_versions.key(some) for some in (next_reading.LINE, next_reading.FALLS, next_reading.RISES)]


def test_it_reads_flat_and_almost_empty_hours() -> None:
    flat = np.full(14400, 140.0)
    assert not [m for m in next_reading.read_hour(flat, None, 4, flat.size)["marks"]]
    flat[4000:] = 0
    next_reading.read_hour(np.where(flat > 0, flat, np.nan), None, 4, flat.size)


def test_version_5_is_the_scored_one_and_changes_only_accelerations() -> None:
    line, falls, chosen = expert_versions.settings_of("5")
    assert (line, falls, chosen) == ({}, {}, rises.RISES)
    for number in range(4):
        trace = invent("noisy", number, 7)
        here = (trace.fhr, trace.uc, trace.fs, trace.fhr.size)
        old, new = display.read_hour(*here), rises.read_hour(*here)
        assert new["trace"] == old["trace"]
        assert [m for m in new["marks"] if m["kind"] != "acceleration"] == [m for m in old["marks"] if m["kind"] != "acceleration"]
        assert new["marks"] == candidates.read_hour(*here, line, falls, chosen)["marks"]
