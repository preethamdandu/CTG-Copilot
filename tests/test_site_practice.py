"""The practice round and the clinician study in a real Chrome. All answers here are invented for the test."""

import json
from pathlib import Path

import pytest

from scripts.choose_sets import choose
from scripts.compare_marks import read_answers
from tests.browser import CHROME, Browser, Site
from tests.site_files import record
from tests.test_site_browser import READY, SEEN, _text, site, tab  # noqa: F401 - fixtures

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
SETS = choose()
MARKS = "Boolean(document.querySelector('#scale-chart .base, #scale-chart .deceleration, #scale-chart .contraction, #scale-chart .acceleration, #overview .base, #overview .deceleration'))"


def _step(tab: Browser, words: str) -> None:
    tab.wait(f"document.getElementById('step-title').textContent.includes({json.dumps(words)}) && {READY}")


# ---- practice


def test_a_practice_round_ends_with_agreement_and_not_a_score(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.open(site.url + "practice.html", READY)
    before = len(tab.requests())
    for k, record_id in enumerate(SETS["practice"], 1):
        _step(tab, f"Recording {k} of 10")
        assert not tab.js(MARKS) and not tab.js(f"{SEEN}('#summary')")
        assert record_id not in _text(tab, "#main")
        hour = record(record_id)["hour"]
        away = 0 if k <= 7 else 30  # agree on the first seven baselines only
        tab.js(f"document.getElementById('my-baseline').value = {hour['baseline_low'] + 0.4 + away:.0f}")
        word = {"inside": "inside", "outside, low": "below", "outside, high": "above"}[hour["variability_range"]]
        tab.js(f"document.querySelector('#ask input[name=variability][value={word}]').click()")
        tab.js("document.querySelector('#ask input[name=decelerations][value=\"cannot assess\"]').click()")
        tab.click("#next")
    tab.wait(f"{SEEN}('#summary')")
    text = _text(tab, "#summary")
    assert "This is agreement, not a score." in text
    rows = tab.js("[...document.querySelectorAll('#agreement tr')].map(r => [...r.children].map(c => c.innerText))")
    assert ["Baseline", "7 of 10"] in rows and ["Variability", "10 of 10"] in rows
    assert ["Any deceleration", "nothing to compare"] in rows
    links = tab.js("[...document.querySelectorAll('#answers a')].map(a => a.getAttribute('href'))")
    assert links == [f"index.html#{i}" for i in SETS["practice"]]
    outside = [url for url in tab.requests()[before:] if not url.startswith(site.url) or not url.endswith((".js", "icon.svg"))]
    assert outside == [] and tab.js("[localStorage.length, sessionStorage.length, document.cookie]") == [0, 0, ""]
    assert tab.js("document.activeElement.id") == "summary-title"


def test_going_back_keeps_the_answers_and_blank_ones_are_left_out(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.open(site.url + "practice.html", READY)
    _step(tab, "Recording 1 of 10")
    tab.js("document.getElementById('my-baseline').value = 133")
    tab.js("document.querySelector('#ask input[value=shorter]').click()")
    tab.click("#next")
    _step(tab, "Recording 2 of 10")
    assert tab.js("document.getElementById('my-baseline').value") == ""
    tab.click("#back")
    _step(tab, "Recording 1 of 10")
    assert tab.js("[document.getElementById('my-baseline').value, document.querySelector('#ask input[value=shorter]').checked]") == ["133", True]
    tab.js("document.querySelector('#ask input[value=none]').click()")
    assert not tab.js("document.querySelector('#ask input[value=shorter]').checked")


# ---- study


def _mark(tab: Browser, start: int, end: int, sort: str = "fall") -> None:
    tab.js(f"document.querySelector('#sort input[value={sort}]').click()")
    tab.js(f"setCursor({start}); setPoint(); setCursor({end}); setPoint()")


def _leaving_is_stopped(tab: Browser) -> bool:
    return tab.js("(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented })()")


def test_the_study_hides_everything_the_code_found(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.open(site.url + "study.html", READY)
    for k, record_id in enumerate(SETS["study"], 1):
        _step(tab, f"Recording {k} of 20: {record_id}")
        assert not tab.js(MARKS) and "baseline" not in _text(tab, "#readout")
        for part in ("#alerts", "#readings", "#category", "#outcome", "#background-line"):
            assert not tab.js(f"Boolean(document.querySelector('{part}'))"), part
        tab.click("#next")
    assert tab.problems() == []


def test_marks_can_be_made_removed_and_downloaded(site: Site, tab: Browser, tmp_path: Path) -> None:  # noqa: F811
    tab.open(site.url + "study.html", READY)
    first = SETS["study"][0]
    _step(tab, first)
    assert not _leaving_is_stopped(tab)
    _mark(tab, 700, 760)
    _mark(tab, 300, 380)
    _mark(tab, 280, 350, "contraction")
    _mark(tab, 1000, 1100)
    assert tab.js("document.querySelectorAll('#my-marks li').length") == 4
    assert tab.js("document.querySelectorAll('#scale-chart .deceleration').length") == 3
    tab.click("#my-marks li:last-child button")
    assert tab.js("document.querySelectorAll('#my-marks li').length") == 3
    _mark(tab, 310, 330)  # overlaps a fall that is already there
    assert "overlaps" in _text(tab, "#mark-message") and tab.js("document.querySelectorAll('#my-marks li').length") == 3
    tab.click("#finished")
    assert _leaving_is_stopped(tab) and "not downloaded" in _text(tab, "#unsaved")
    tab.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(tmp_path))
    before = len(tab.requests())
    tab.click("#download")
    path = tmp_path / "ctg-marks.json"
    for _ in range(100):
        if path.is_file():
            break
        tab.js("new Promise(done => setTimeout(done, 50))")
    data = json.loads(path.read_text())
    assert set(data) == {"format", "recordings"} and set(data["recordings"]) == {first}
    assert read_answers(path) == {first: {"falls": [(300, 380), (700, 760)], "contractions": [(280, 350)]}}
    assert [url for url in tab.requests()[before:] if not url.startswith("blob:")] == []
    assert not _leaving_is_stopped(tab)
    # go on from the file on a fresh page
    tab.open(site.url + "study.html", READY)
    _step(tab, first)
    tab.choose_files("#continue", [path])
    tab.wait("document.querySelectorAll('#my-marks li').length === 3")
    assert tab.js("document.getElementById('finished').checked") and "1 of 20 finished" in _text(tab, "#progress")
    assert not _leaving_is_stopped(tab)


def test_a_wrong_file_changes_nothing(site: Site, tab: Browser, tmp_path: Path) -> None:  # noqa: F811
    tab.open(site.url + "study.html", READY)
    _step(tab, SETS["study"][0])
    _mark(tab, 300, 380)
    for k, text in enumerate(("not json", '{"format": "ctg-marks-1", "recordings": {"9999": {"finished": true, "falls": [], "contractions": []}}}', '{"format": "ctg-marks-1", "recordings": {"%s": {"finished": true, "falls": [["<b>", 5]], "contractions": []}}}' % SETS["study"][0])):
        path = tmp_path / f"wrong{k}.json"
        path.write_text(text)
        tab.js("document.getElementById('unsaved').textContent = ''")
        tab.choose_files("#continue", [path])
        tab.wait("document.getElementById('unsaved').textContent.includes('cannot be used')")
        assert tab.js("document.querySelectorAll('#my-marks li').length") == 1


def test_marks_can_be_made_with_the_keyboard(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.open(site.url + "study.html", READY)
    _step(tab, SETS["study"][0])
    tab.js("document.getElementById('scale-scroll').focus()")
    tab.key("Home", 36)
    tab.key("Enter", 13, "\r")
    tab.key("PageDown", 34)
    tab.key("Enter", 13, "\r")
    assert _text(tab, "#my-marks li").startswith("Fall, −60:00 to −59:00, 1 min")
