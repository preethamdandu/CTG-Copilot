"""The choice of settings and the held-out score, on invented results."""

import json

import numpy as np

from ctg.config import repo_root
from scripts import expert_versions as ev
from scripts.expert_versions import PRESENT, Version, choose, held_out, key, report, totals
from scripts.invented_traces import SETS

NAMES = [f"train{k:02d}.fhr" for k in range(1, 67)]
A, B = {"window": 1.0}, {"window": 2.0}
LONG = (1, 1, 1)


def _row(present: float, a: float, b: float, a_falls: tuple[int, int, int] = (9, 10, 10)) -> dict:
    def one(madi: float, falls: tuple[int, int, int], long: tuple[int, int, int]) -> dict:
        return {"madi": madi, "falls": {"present": (*falls, *long)}, "rises": {"present": (5, 10, 10)}}

    return {"present": one(present, (8, 10, 10), (1, 2, 1)), key(A): one(a, a_falls, LONG), key(B): one(b, (9, 10, 10), LONG)}


def test_the_lowest_madi_wins_only_among_settings_that_keep_the_falls() -> None:
    version = Version([A, B])
    good = [_row(10, 5, 6) for _ in NAMES]
    assert choose(good, version, good)[0] == key(A)
    bad = [_row(10, 5, 6, a_falls=(7, 10, 10)) for _ in NAMES]
    assert choose(bad, version, bad)[0] == key(B)


def test_a_recording_is_scored_with_settings_chosen_without_it() -> None:
    fold = ev.expert_check.folds(NAMES)[0]
    rows = [_row(10, 5, 6) if name not in fold else _row(10, 90, 1) for name in NAMES]
    result = held_out(rows, Version([A, B]), rows, NAMES)
    assert all(result["madi"][NAMES.index(name)] == 90 for name in fold)  # B is better there, and that is not known


def test_the_report_applies_the_rule() -> None:
    rows = [_row(10 + k / 10, 5 + k / 10, 6 + k / 10) for k in range(66)]
    old = held_out(rows, Version(), rows, NAMES)
    good = report(held_out(rows, Version([A, B]), rows, NAMES), old, [])
    assert good["better"] and good["madi_difference"] == [-5.0, -5.0, -5.0] and good["long_unmatched"] == 0
    assert not report(old, old, [])["better"] and totals(old["counts"])["long_unmatched"] == 66
    assert good["intervals"]["falls_f1"] == [0.9, 0.9]


def test_the_present_version_has_the_published_numbers() -> None:
    present = json.loads(ev.OUT.read_text())["present"]
    site = json.loads(ev.expert_check.OUT.read_text())
    events = site["events"]["This site"]
    assert present["madi"] == site["baseline"]["This site"]["madi"]
    assert (present["falls_f1"], present["accelerations_f1"]) == (events["falls"]["f1"], events["accelerations"]["f1"])
    assert (present["long_matched"], present["long_unmatched"]) == (28, 52)


def test_at_most_eight_versions_and_all_are_written_down() -> None:
    text = (ev.repo_root() / "docs" / "expert_versions.md").read_text()
    names = [name for name in ev.VERSIONS if name != "present"]
    assert len(names) <= 8 and all(f"**Version {name}:" in text for name in names)
    assert key(PRESENT) == "present" and np.unique([key(s) for s in ev.MEDIANS]).size == 24


def test_no_model_reads_a_recording_that_it_was_trained_on(monkeypatch) -> None:
    marks = [ev.Expert(name, *[np.empty(0)] * 5) for name in NAMES]
    folds = ev.expert_check.folds(NAMES)
    number = {name: k for k, fold in enumerate(folds) for name in fold}
    monkeypatch.setattr(ev.new_reading, "train", lambda table, _answers: set(table[:, 0].astype(int)))
    monkeypatch.setattr(ev, "run", lambda work, jobs: [work(job) for job in jobs])
    monkeypatch.setattr(ev, "lessons", lambda e: (np.array([[NAMES.index(e.name)]]), np.ones(1)))
    monkeypatch.setattr(ev, "read_all", lambda job: (job[0].name, job[4]))
    for out, rows in enumerate(ev.trained_rows(marks, Version())):
        for name, used in rows:
            assert not {number[NAMES[k]] for k in used} & {out, number[name]} and used


def test_the_table_lists_every_version_with_its_numbers() -> None:
    text = (ev.repo_root() / "docs" / "expert_versions.md").read_text()
    saved = json.loads(ev.OUT.read_text())
    rows = ev.table_rows(saved)
    assert len(rows) == len(saved) and set(saved) <= set(ev.VERSIONS) and all(row in text for row in rows)


def test_the_results_page_and_the_readme_tell_what_was_tried() -> None:
    root = repo_root()
    saved = json.loads(ev.OUT.read_text())
    invented = json.loads((root / "docs" / "next_reading_safety.json").read_text())["invented"]
    found = {name: [sum(sets[s]["kinds"]["prolonged"][k] for s in SETS) for k in ("found", "true")] for name, sets in invented.items()}
    page = (root / "web" / "results.html").read_text()
    part = page[page.index('<section id="versions-tried">') : page.index('<section id="readings-accuracy">')]
    for name in ("present", "1", "2", "3", "4", "6", "7"):
        r = saved[name]
        cells = [f"{r['madi']:.2f}%", f"{r['falls_f1']:.3f}", f"{r['accelerations_f1']:.3f}", r["long_matched"], r["long_unmatched"], "" if name == "present" else "yes" if r["better"] else "no"]
        assert "".join(f"<td>{cell}</td>" for cell in cells) in part, name
    five = saved["5"]
    assert f"<td>{five['madi']:.2f}%</td><td>{five['falls_f1']:.3f}</td><td>{five['accelerations_f1']:.3f}</td><td>{five['long_matched']}</td><td>{five['long_unmatched']}</td><td>yes, the rule for accelerations</td>" in part
    now, then = json.loads((root / "docs" / "rises_change.json").read_text())["accelerations"]
    safety = json.loads((root / "docs" / "safety_check.json").read_text())
    lost = len({row["record_id"] for row in safety["7"]["recordings"]["lost_first"]})
    readme = (root / "README.md").read_text()
    for text in (part, readme):
        assert "off until the blind test" in text and str(now) in text and f"marks {then}" in text and "more reassuring" in text
        assert f"marks {saved['6']['long_unmatched']} long falls" in text and f"in {lost} of" in text
        assert f"{found['new'][0]} of {found['new'][1]}" in text and f"finds {found['old'][0]}" in text
        assert "41 of" in text and "233 of" in text and "switched off" in text
