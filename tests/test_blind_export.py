"""The export for the blind test. No blind file is read here."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat

from scripts import blind_export as be
from scripts.expert_check import FOLDER, FS, read_fhr

HOUR = 3600


def _record(minutes: float, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    t = np.arange(int(60 * FS * minutes)) / FS
    rate = 140 + 4 * np.sin(t / 5) + rng.normal(0, 1, t.size)
    for start in range(300, int(60 * minutes) - 200, 600):
        rate -= 40 * np.exp(-(((t - start) / 25) ** 2))
        rate += 25 * np.exp(-(((t - start - 200) / 9) ** 2))  # too short above 15 bpm for the present rule
    return np.round(4 * rate) / 4, np.zeros(t.size)


def _save(path: Path, rate: np.ndarray, uc: np.ndarray) -> None:
    data = np.zeros(rate.size, dtype=[("one", "<u2"), ("two", "<u2"), ("uc", "u1"), ("unused", "u1")])
    data["one"], data["uc"] = np.round(4 * rate), 2 * uc
    path.write_bytes(bytes(4) + data.tobytes())


def test_events_cut_by_a_window_edge_are_joined_and_others_are_not() -> None:
    assert be.join([(100, 200), (200, 260), (260, 300)], [200.0]) == [(100, 260), (260, 300)]
    assert be.join([(150, 199), (200, 260)], [200.0]) == [(150, 199), (200, 260)]
    assert be.join([], [200.0]) == []


def test_every_sample_gets_a_baseline() -> None:
    line = np.array([np.nan, 140, np.nan, 144, np.nan])
    assert be.fill(line).tolist() == [140, 140, 142, 144, 144]
    with pytest.raises(ValueError, match="no baseline"):
        be.fill(np.full(4, np.nan))


def test_the_two_entries_share_baseline_and_falls_and_odd_recordings_do_not_stop_the_run(tmp_path: Path) -> None:
    rate, uc = _record(150)
    holes = rate.copy()
    holes[: 95 * 60 * FS] = 0
    holes[-40 * 60 * FS :] = 0
    short, short_uc = _record(8, 3)
    for name, some, other in (("train01.fhr", rate, uc), ("train02.fhr", holes, uc), ("train03.fhr", short, short_uc)):
        _save(tmp_path / name, some, other)
    parts = {"train01.fhr": np.array([[10.0, 12.0]]), "train02.fhr": np.zeros((0, 2)), "train03.fhr": np.zeros((0, 2))}
    assert be.run(tmp_path, parts, tmp_path / "out") == {"present": [], "version5": []}
    old, new = (be.read_back(tmp_path / "out" / file) for file in be.FILES.values())
    assert list(old) == list(new) == ["train01.fhr", "train02.fhr", "train03.fhr"]
    for name in old:
        assert (old[name]["baseline"] == new[name]["baseline"]).all() and (old[name]["decelerations"] == new[name]["decelerations"]).all()
    assert old["train01.fhr"]["baseline"].size == rate.size and len(old["train01.fhr"]["decelerations"]) >= 10
    assert len(new["train01.fhr"]["accelerations"]) > len(old["train01.fhr"]["accelerations"])
    first = (tmp_path / "out" / be.FILES["present"]).read_bytes()
    be.run(tmp_path, parts, tmp_path / "again")
    assert (tmp_path / "again" / be.FILES["present"]).read_bytes() == first


def test_wrong_forms_are_found() -> None:
    fine = {"baseline": np.full(4800, 140.0), "accelerations": np.array([[1.0, 2.0], [3.0, 4.0]]), "decelerations": np.zeros((0, 2))}
    assert be.problems({"a": fine}, {"a": 4800}) == []
    for change in (
        {"baseline": np.full(4799, 140.0)}, {"baseline": np.full(4800, np.nan)}, {"baseline": np.full(4800, 0.0)},
        {"accelerations": np.array([[2.0, 1.0]])}, {"accelerations": np.array([[1.0, 21.0]])}, {"decelerations": np.array([[1.0, 3.0], [2.0, 4.0]])},
    ):
        assert len(be.problems({"a": fine | change}, {"a": 4800})) == 1
    assert be.problems({"a": fine}, {"a": 4800, "b": 4800})


@pytest.mark.skipif(not FOLDER.is_dir(), reason="needs the public FHRMA download")
def test_the_file_has_the_shape_of_the_published_ones(tmp_path: Path) -> None:
    raw, uc = read_fhr(FOLDER / "traindata" / "train01.fhr")
    be.write(tmp_path / "x.mat", [be.export("train01.fhr", raw, uc, np.zeros((0, 2)), be.READERS["present"])] * 2)
    ours, theirs = (loadmat(p, variable_names=["data"])["data"] for p in (tmp_path / "x.mat", FOLDER / "analyses" / "MT_std.mat"))
    row = next(r for r in theirs.ravel() if str(r["filename"].ravel()[0]) == "train01.fhr")
    assert ours.shape == (1, 2) and ours.dtype.names == theirs.dtype.names == be.FIELDS
    mine = ours[0, 0]
    assert mine["baseline"].shape == row["baseline"].shape and mine["baseline"].dtype == row["baseline"].dtype
    assert mine["filename"].shape == row["filename"].shape and mine["filename"][0] == row["filename"][0]
    assert all(mine[k].ndim == 2 and mine[k].shape[1] == row[k].shape[1] == 2 and mine[k].dtype == row[k].dtype for k in ("accelerations", "decelerations"))


def test_the_frozen_list_is_what_python_loads_and_the_checksums_are_current() -> None:
    code = "import sys; from pathlib import Path; from scripts import blind_export as b; print(*sorted(str(Path(m.__file__).resolve().relative_to(b.ROOT)) for m in list(sys.modules.values()) if getattr(m, '__file__', None) and Path(m.__file__).resolve().is_relative_to(b.ROOT) and Path(m.__file__).resolve().relative_to(b.ROOT).parts[0] in ('ctg', 'scripts', 'viewer')))"
    loaded = subprocess.run([sys.executable, "-c", code], cwd=be.ROOT, env={"PYTHONPATH": str(be.ROOT)}, capture_output=True, text=True, check=True).stdout.split()
    assert sorted({*loaded, "viewer/display.py"}) == sorted(be.FROZEN)  # version 5 runs copies of display.py and hour.py
    assert be.SUMS.read_text() == be.sums()
    plan = (be.ROOT / "docs" / "blind_test_plan.md").read_text()
    assert all(line in plan for line in be.SUMS.read_text().splitlines())


def test_the_blind_run_is_refused_after_a_change_and_a_second_time(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(be, "blind_unreliable", lambda: pytest.fail("a blind entry was read"))
    monkeypatch.setattr(be, "sums", lambda: "another")
    with pytest.raises(PermissionError, match="changed"):
        be.blind()
    monkeypatch.undo()
    monkeypatch.setattr(be, "blind_unreliable", lambda: pytest.fail("a blind entry was read"))
    monkeypatch.setattr(be, "OUT", tmp_path)
    (tmp_path / be.FILES["version5"]).write_bytes(b"x")

    class Done:
        returncode = 0

    monkeypatch.setattr(be.subprocess, "run", lambda *_a, **_k: Done())
    with pytest.raises(PermissionError, match="once"):
        be.blind()
    Done.returncode = 1
    with pytest.raises(PermissionError, match="not public"):
        be.blind()


def test_the_saved_check_and_the_plan_agree() -> None:
    saved = json.loads(be.CHECK.read_text())
    plan = (be.ROOT / "docs" / "blind_test_plan.md").read_text()
    for who, r in saved.items():
        assert r["form"] == [] and r["known"] == be.KNOWN[who] and r["matches"] == be.matches(r["scored"], r["known"])
        assert f"| {r['scored']['madi']:.2f}% | {r['scored']['falls']:.3f} | {r['scored']['accelerations']:.3f} |" in plan
    assert "train" not in be.CHECK.read_text()
