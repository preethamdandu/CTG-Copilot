"""The clinician study in a real Chrome. All answers here are invented for the test. Rules: docs/study_rules.md."""

import json
import re
from pathlib import Path

import pytest

from ctg.config import repo_root
from scripts.choose_sets import WINDOW_SECONDS, choose, expected_marks, planned_minutes, window_of
from scripts.compare_marks import read_answers
from tests.browser import CHROME, Browser, Site
from tests.site_files import record
from tests.test_site_browser import READY, SEEN, _text, site, tab  # noqa: F401 - fixtures
from tests.test_site_practice import MARKS, _step

SETS = choose()
needs_chrome = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
SAVED = "JSON.parse(localStorage.getItem('study-answers') || 'null')"
FIRST = SETS["windows"][0]


def _open(tab: Browser, site: Site) -> None:  # noqa: F811
    """A fresh visit: nothing is saved from another test."""
    tab.open(site.url + "study.html", READY)
    tab.js("localStorage.clear()")
    tab.open(site.url + "how.html", "document.readyState === 'complete'")
    tab.open(site.url + "study.html", READY)


def _mark(tab: Browser, start: int, end: int, sort: str = "fall") -> None:
    tab.js(f"document.querySelector('#sort input[value={sort}]').click()")
    tab.js(f"setCursor({start}); setPoint(); setCursor({end}); setPoint()")


def _pick(tab: Browser, name: str, value: str) -> None:
    tab.js(f"document.querySelector('#questions input[name={name}][value=\"{value}\"]').click()")


OPTIONS = {
    "variability": ["below", "inside", "above", "cannot assess"],
    "impression": ["normal", "suspicious", "pathological", "cannot assess"],
}


def _option(name: str, value: str) -> str:
    return f'#questions input[name={name}][value="{value}"]'


def _chosen(tab: Browser, name: str, place: str = "1") -> tuple[str, str]:
    """The selected button and the saved answer."""
    button = tab.js(f"document.querySelector('#questions input[name={name}]:checked')?.value")
    return button, tab.js(f"{SAVED}.recordings['{place}'].{name}")


def _baseline(tab: Browser, value: int) -> None:
    tab.js(f"(() => {{ const b = document.getElementById('window-baseline'); b.value = {value}; b.dispatchEvent(new Event('change', {{ bubbles: true }})) }})()")


def answer_all(tab: Browser, k: int) -> None:
    """One invented recording: a fall and a contraction, or nothing, or not to be assessed."""
    start = SETS["windows"][k]
    if k % 5 == 4:
        _pick(tab, "falls_seen", "cannot assess")
    else:
        if k % 5 == 3:
            _pick(tab, "falls_seen", "none")
        else:
            _mark(tab, start + 60 + k, start + 110 + k)
        _baseline(tab, 135)
        _pick(tab, "variability", "inside")
    if k % 7 == 6:
        _pick(tab, "contractions_seen", "cannot assess")
    else:
        _mark(tab, start + 200, start + 280, "contraction")
    _pick(tab, "impression", ["normal", "suspicious", "pathological", "cannot assess"][k % 4])


def _download(tab: Browser, folder: Path) -> Path:
    tab.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(folder))
    tab.click("#download")
    for _ in range(100):
        if found := list(folder.glob("ctg-study-*.json")):
            return found[0]
        tab.js("new Promise(done => setTimeout(done, 50))")
    raise AssertionError("nothing was downloaded")


# ---- the windows


def test_the_windows_follow_the_rule_and_use_only_the_presence_of_signal() -> None:
    assert len(SETS["windows"]) == 20 and json.dumps(SETS) in (repo_root() / "web" / "sets.js").read_text()
    empty = {"fhr": [None if 600 <= k < 1200 else 140.0 for k in range(3600)], "uc_unusable": [{"start": 1200, "end": 1500}]}
    assert [window_of(k, empty) for k in range(7)] == [0, 1800, 1800, 1800, 2400, 3000, 0]
    for place, (record_id, start) in enumerate(zip(SETS["study"], SETS["windows"], strict=True)):
        rate = record(record_id)["trace"]["fhr"][start : start + WINDOW_SECONDS]
        assert sum(v is None for v in rate) <= 90, place


def test_the_page_and_the_rules_give_the_planned_work() -> None:
    marks = expected_marks(SETS)
    minutes = planned_minutes(sum(marks.values()))
    page = " ".join((repo_root() / "web" / "study.html").read_text().split())
    assert 25 <= minutes <= 35 and f"about {minutes} minutes" in page and f"about {sum(marks.values())} marks" in page
    assert "voluntary" in page and "the person who sent you the invitation" in page and "@" not in page


# ---- the page


@needs_chrome
def test_the_study_shows_the_place_and_never_the_record_number(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    for k, record_id in enumerate(SETS["study"], 1):
        _step(tab, f"Recording {k} of 20")
        assert not tab.js(MARKS) and "baseline" not in _text(tab, "#readout")
        assert not re.search(rf"\b{record_id}\b", tab.js("document.body.textContent"))
        for part in ("#alerts", "#readings", "#category", "#outcome", "#background-line"):
            assert not tab.js(f"Boolean(document.querySelector('{part}'))"), part
        start = SETS["windows"][k - 1]
        box = tab.js("[...document.querySelectorAll('#scale-chart .outside')].map(e => [+e.getAttribute('x'), +e.getAttribute('width')])")
        width = tab.js("document.getElementById('scale-chart').width.baseVal.value")
        assert width - sum(w for _x, w in box) == pytest.approx(width / 6, abs=1)
        view = tab.js("(() => { const s = document.getElementById('scale-scroll'); return [s.scrollLeft / s.scrollWidth * 3600, (s.scrollLeft + s.clientWidth) / s.scrollWidth * 3600] })()")
        assert view[0] <= start + 1 and view[1] >= start + WINDOW_SECONDS - 1  # the window is in view at once
        if k < 20:
            tab.click("#next")
    assert tab.problems() == []


@needs_chrome
def test_the_worked_example_is_invented_and_defines_both_events(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    text = " ".join(_text(tab, "#example").split())
    for part in ("invented", "not in the study", "leaves its baseline", "returns", "starts to rise", "resting level"):
        assert part in text, part
    assert tab.js("document.querySelectorAll('#example-chart .deceleration').length") == 2
    assert tab.js("document.querySelectorAll('#example-chart .contraction').length") == 2


@needs_chrome
def test_marks_must_start_in_the_window_and_can_be_adjusted(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    _mark(tab, FIRST + 700, FIRST + 760)
    assert "starts outside" in _text(tab, "#mark-message") and tab.js("ownMarks.length") == 0
    _mark(tab, FIRST + 560, FIRST + 640)  # may end after it
    _mark(tab, FIRST + 100, FIRST + 160)
    _mark(tab, FIRST + 90, FIRST + 170, "contraction")
    _mark(tab, FIRST + 120, FIRST + 140)
    assert "overlaps" in _text(tab, "#mark-message") and tab.js("ownMarks.length") == 3
    nudge = "(b => {{ b.focus(); b.click() }})(document.querySelector('#my-marks [data-key=\"fall-0\"] [data-edge={}][data-by=\"{}\"]'))"
    tab.js(nudge.format("start", -5))
    tab.js(nudge.format("end", 1))
    assert tab.js(f"{SAVED}.recordings['1'].falls[0]") == [FIRST + 95, FIRST + 161]
    assert tab.js("document.activeElement.dataset.edge") == "end"
    for _ in range(30):
        tab.js(nudge.format("end", -5))
    first = tab.js(f"{SAVED}.recordings['1'].falls[0]")
    assert first[0] == FIRST + 95 and first[1] > first[0]
    tab.js("document.querySelector('#my-marks [data-key=\"fall-0\"] .remove').click()")
    assert tab.js("ownMarks.length") == 2


@needs_chrome
def test_a_recording_is_finished_only_when_every_question_is_answered(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    tab.click("#finish")
    text = _text(tab, "#missing")
    for part in ("falls", "contractions", "baseline", "variability", "overall impression"):
        assert part in text, part
    assert "Recording 1 of 20" in _text(tab, "#step-title")
    _mark(tab, FIRST + 100, FIRST + 160)
    assert tab.js("document.querySelector('#questions input[name=falls_seen]:checked').value") == "marked"
    _pick(tab, "falls_seen", "none")  # there is a mark, so this cannot be
    assert tab.js("document.querySelector('#questions input[name=falls_seen]:checked').value") == "marked"
    assert "Remove" in _text(tab, "#falls-message")
    _pick(tab, "contractions_seen", "cannot assess")
    tab.js("document.getElementById('baseline-unclear').click()")
    _pick(tab, "variability", "cannot assess")
    _pick(tab, "impression", "suspicious")
    tab.click("#finish")
    _step(tab, "Recording 2 of 20")
    assert "1 of 20 finished" in _text(tab, "#progress")
    _pick(tab, "falls_seen", "cannot assess")
    assert tab.js("document.getElementById('window-baseline').disabled")  # nothing to ask when the rate cannot be assessed
    _pick(tab, "contractions_seen", "none")
    _pick(tab, "impression", "cannot assess")
    tab.click("#finish")
    _step(tab, "Recording 3 of 20")
    saved = tab.js(f"{SAVED}.recordings")
    assert saved["1"]["baseline"] == "cannot assess" and saved["2"] == {
        "finished": True, "falls": [], "contractions": [], "falls_seen": "cannot assess", "contractions_seen": "none",
        "baseline": "", "variability": "", "impression": "cannot assess"}


@needs_chrome
@pytest.mark.parametrize("name", list(OPTIONS))
def test_every_answer_can_be_changed_to_every_other(site: Site, tab: Browser, tmp_path: Path, name: str) -> None:  # noqa: F811
    _open(tab, site)
    options = OPTIONS[name]
    for first in options:  # by mouse
        for second in options:
            if first == second:
                continue
            for value in (first, second):
                tab.click(_option(name, value))
                assert _chosen(tab, name) == (value, value), (first, second)
    for step, (key, code) in ((1, ("ArrowRight", 39)), (-1, ("ArrowLeft", 37)), (1, ("ArrowDown", 40)), (-1, ("ArrowUp", 38))):
        for start in range(len(options)):  # by arrow keys, once around, so every other option is reached
            tab.click(_option(name, options[start]))
            for k in range(1, len(options)):
                tab.key(key, code)
                value = options[(start + step * k) % len(options)]
                assert _chosen(tab, name) == (value, value), (key, options[start], k)
    for value in options:
        tab.click(_option(name, value))
        tab.open(site.url + "study.html", READY)
        assert _chosen(tab, name) == (value, value), "after a reload"
        folder = tmp_path / value.replace(" ", "-")
        folder.mkdir()
        assert json.loads(_download(tab, folder).read_text())["recordings"]["1"][name] == value
    assert not any(tab.js("[...document.querySelectorAll('.refusal')].map(e => e.textContent)")) and tab.problems() == []


@needs_chrome
def test_an_answer_of_a_finished_recording_can_be_changed_and_is_saved(site: Site, tab: Browser, tmp_path: Path) -> None:  # noqa: F811
    _open(tab, site)
    answer_all(tab, 0)
    tab.click("#finish")
    _step(tab, "Recording 2 of 20")
    tab.click("#back")
    _step(tab, "Recording 1 of 20")
    tab.click(_option("variability", "above"))
    tab.click(_option("impression", "pathological"))
    tab.open(site.url + "study.html", READY)
    row = tab.js(f"{SAVED}.recordings['1']")
    assert (row["variability"], row["impression"], row["finished"]) == ("above", "pathological", True)
    assert "1 of 20 finished" in _text(tab, "#progress")
    saved = read_answers(_download(tab, tmp_path))["recordings"]["1"]
    assert (saved["variability"], saved["impression"]) == ("above", "pathological")


@needs_chrome
@pytest.mark.parametrize("size", [(1366, 700, False), (390, 844, True)])
@pytest.mark.parametrize(("sort", "kind"), [("falls", "fall"), ("contractions", "contraction")])
def test_a_refused_answer_is_explained_beside_its_question(site: Site, size: tuple, sort: str, kind: str) -> None:  # noqa: F811
    in_view = f"(() => {{ const e = document.getElementById('{sort}-message'), r = e.getBoundingClientRect(), top = document.elementFromPoint(r.left + 5, r.top + r.height / 2); return e.textContent !== '' && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && e.contains(top) }})()"
    with Browser(*size) as tab:  # noqa: F811
        _open(tab, site)
        _mark(tab, FIRST + 100, FIRST + 160, kind)
        for value in ("none", "cannot assess"):
            tab.click(_option(f"{sort}_seen", value))
            assert _chosen(tab, f"{sort}_seen") == ("marked", "marked")
            assert f"Remove your marks of {sort} first" in _text(tab, f"#{sort}-message") and tab.js(in_view)
        assert tab.js(f"document.getElementById('{sort}-message').closest('fieldset').contains(document.querySelector('input[name={sort}_seen]'))")
        tab.js("document.querySelector('#my-marks .remove').click()")
        assert _text(tab, f"#{sort}-message") == ""
        tab.click(_option(f"{sort}_seen", "marked"))
        assert "not marked any" in _text(tab, f"#{sort}-message") and tab.js(in_view)
        tab.click(_option(f"{sort}_seen", "none"))
        assert _chosen(tab, f"{sort}_seen") == ("none", "none") and _text(tab, f"#{sort}-message") == ""


@needs_chrome
def test_a_whole_study_with_a_reload_halfway(site: Site, tab: Browser, tmp_path: Path) -> None:  # noqa: F811
    _open(tab, site)
    before = len(tab.requests())
    code = _text(tab, "#reader-code")
    assert re.fullmatch(r"[A-Z2-9]{6}", code)
    tab.js("(() => { const r = document.getElementById('role'); r.value = 'midwife'; r.dispatchEvent(new Event('change', { bubbles: true })) })()")
    for k in range(20):
        if k == 10:
            tab.open(site.url + "how.html", "document.readyState === 'complete'")
            tab.open(site.url + "study.html", READY)
            assert "10 of 20 finished" in _text(tab, "#progress") and _text(tab, "#reader-code") == code
        _step(tab, f"Recording {k + 1} of 20")  # after the reload it goes on where it stopped
        answer_all(tab, k)
        tab.click("#finish")
    tab.wait("document.getElementById('progress').textContent.includes('20 of 20')")
    path = _download(tab, tmp_path)
    assert path.name == f"ctg-study-{code}.json"
    data = json.loads(path.read_text())
    assert set(data) == {"format", "reader", "role", "years", "recordings"} and data["role"] == "midwife" and data["years"] == ""
    assert not set(SETS["study"]) & set(re.findall(r'"(\d{4})"', path.read_text()))
    answers = read_answers(path)
    assert answers["reader"] == code and len(answers["recordings"]) == 20
    assert not [url for url in tab.requests()[before:] if not url.startswith((site.url, "blob:"))]
    # the same file on another device
    _open(tab, site)
    tab.choose_files("#continue", [path])
    tab.wait("document.getElementById('progress').textContent.includes('20 of 20')")
    assert _text(tab, "#reader-code") == code
    # and gone when asked
    tab.js("window.confirm = () => true")
    tab.click("#delete")
    _step(tab, "Recording 1 of 20")
    assert "0 of 20" in _text(tab, "#progress") and _text(tab, "#reader-code") != code
    assert not tab.js(f"Object.keys(({SAVED} || {{ recordings: {{}} }}).recordings).length") and code not in tab.js("JSON.stringify(localStorage)")


@needs_chrome
def test_old_and_wrong_files_change_nothing_and_say_why(site: Site, tab: Browser, tmp_path: Path) -> None:  # noqa: F811
    _open(tab, site)
    _mark(tab, FIRST + 100, FIRST + 160)
    cases = {
        "older version": '{"format": "ctg-marks-1", "recordings": {}}',
        "cannot be used": "not json",
        "cannot be used ": '{"format": "ctg-study-2", "reader": "ABC234", "role": "Jane", "years": "", "recordings": {}}',
        "cannot be used  ": '{"format": "ctg-study-2", "reader": "ABC234", "role": "", "years": "", "recordings": {"1": {"finished": true, "falls": [["<b>", 5]]}}}',
    }
    for k, (words, text) in enumerate(cases.items()):
        path = tmp_path / f"wrong{k}.json"
        path.write_text(text)
        tab.js("document.getElementById('file-note').textContent = ''")
        tab.choose_files("#continue", [path])
        tab.wait(f"document.getElementById('file-note').textContent.includes({json.dumps(words.strip())})")
        assert tab.js("ownMarks.length") == 1


@needs_chrome
def test_a_type_is_optional_and_never_judged(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    _mark(tab, FIRST + 100, FIRST + 160)
    _mark(tab, FIRST + 90, FIRST + 170, "contraction")
    assert tab.js("document.querySelectorAll('#my-marks select').length") == 1  # falls only
    options = tab.js("[...document.querySelector('#my-marks select').options].map(o => o.textContent)")
    assert options == ["no type", "early", "late", "variable", "prolonged", "other"]
    tab.js("(() => { const s = document.querySelector('#my-marks select'); s.value = 'late'; s.dispatchEvent(new Event('change', { bubbles: true })) })()")
    assert tab.js(f"{SAVED}.recordings['1'].falls") == [[FIRST + 100, FIRST + 160, "late"]]
    assert not re.search(r"\b(right|wrong|correct|code says)\b", _text(tab, "#my-marks"))


@needs_chrome
def test_marks_can_be_made_with_the_keyboard(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site)
    tab.js("document.getElementById('scale-scroll').focus()")
    tab.key("Home", 36)
    tab.key("Enter", 13, "\r")
    tab.key("PageDown", 34)
    tab.key("Enter", 13, "\r")
    assert _text(tab, "#my-marks li").startswith("Fall, −60:00 to −59:00, 1 min")


@needs_chrome
def test_a_phone_gets_a_wide_trace_and_the_advice_to_use_a_computer(site: Site) -> None:  # noqa: F811
    with Browser(390, 844, phone=True) as phone:
        phone.open(site.url + "study.html", READY)
        assert phone.js(f"{SEEN}('#narrow')") and "computer" in _text(phone, "#narrow")
        assert "3 cm/min" in _text(phone, "#scale-text")
        assert phone.js("document.documentElement.scrollWidth <= innerWidth")
        _mark(phone, FIRST + 100, FIRST + 160)
        size = phone.js("(() => { const r = document.querySelector('#my-marks [data-edge=start]').getBoundingClientRect(); return [r.width, r.height] })()")
        assert min(size) >= 40
    with Browser(1360, 900) as wide:
        wide.open(site.url + "study.html", READY)
        assert not wide.js(f"{SEEN}('#narrow')") and "1 cm/min" in _text(wide, "#scale-text")


@needs_chrome
def test_without_storage_the_page_says_so_and_stops_an_early_exit(site: Site) -> None:  # noqa: F811
    with Browser(1360, 900) as tab:
        tab.call("Page.addScriptToEvaluateOnNewDocument", source="Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked') } })")
        tab.open(site.url + "study.html", READY)
        leaving = "(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented })()"
        assert not tab.js(leaving)
        _mark(tab, FIRST + 100, FIRST + 160)
        assert tab.js(leaving) and "cannot save" in _text(tab, "#save-note") and tab.problems() == []


def test_the_privacy_text_names_what_is_saved() -> None:
    page = " ".join((repo_root() / "web" / "how.html").read_text().split())
    assert "Delete my answers" in page and "study answers" in page and "remembers one thing" not in page
