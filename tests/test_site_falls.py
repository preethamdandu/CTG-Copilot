"""No type of fall anywhere: measured facts instead, and a mark on falls that touch missing signal."""

import json
import re

import pytest

from ctg.config import repo_root
from scripts.choose_sets import choose
from tests.browser import CHROME, Browser, Site
from tests.site_files import WEB, record, shown_ids
from tests.test_site_browser import READY, SEEN, _show, _text, site, tab  # noqa: F401 - fixtures

LINE = "This site does not name the type of fall. Judge it from the trace."
NEAR = "near missing signal, check trace"
TYPES = re.compile(r"\b(early|late|variable|type not clear|unclear)\b", re.I)
browser = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")


def _falls(record_id: str) -> list[dict]:
    return [m for m in record(record_id)["marks"] if m["kind"] == "fall"]


def test_no_saved_reading_or_replay_names_a_type() -> None:
    for record_id in shown_ids():
        data = {k: v for k, v in record(record_id).items() if k != "v7"}  # the saved words of the model stay as they were
        assert not TYPES.search(json.dumps(data)), record_id
        assert not TYPES.search((WEB / "replay" / f"{record_id}.js").read_text()), record_id


def test_saved_falls_that_touch_a_gap_are_marked() -> None:
    marked = 0
    for record_id in shown_ids():
        rate = record(record_id)["trace"]["fhr"]
        for fall in _falls(record_id):
            inside = None in rate[fall["start"] + 1 : fall["end"] - 1]
            assert fall.get("near_gap") or not inside, (record_id, fall)
            marked += "near_gap" in fall
    assert 0 < marked < sum(len(_falls(i)) for i in shown_ids()) / 4


def _words(seconds: int) -> str:
    minutes, rest = divmod(seconds, 60)
    return " ".join([f"{minutes} min"] * bool(minutes) + [f"{rest} s"] * bool(rest))


def _timing(fall: dict) -> str:
    if fall["lag"] is None:
        return "timing not clear"
    if fall["lag"] == 0:
        return "at the peak"
    return f"{_words(abs(fall['lag']))} {'after' if fall['lag'] > 0 else 'before'} the peak"


@browser
def test_each_fall_is_listed_with_its_facts(site: Site, tab: Browser) -> None:  # noqa: F811
    chosen = [next(i for i in shown_ids() if any(test(m) for m in _falls(i))) for test in (
        lambda m: "near_gap" in m, lambda m: m["lag"] is None, lambda m: (m["lag"] or 0) < 0, lambda m: m["lag"] == 0, lambda m: m["seconds"] > 300)]
    for record_id in chosen:
        _show(tab, site, record_id)
        rows = tab.js("[...document.querySelectorAll('#falls tbody tr')].map(r => [...r.children].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
        falls = _falls(record_id)
        assert len(rows) == len(falls)
        for k, (row, fall) in enumerate(zip(rows, falls, strict=True), 1):
            assert row[0].startswith(f"{k} ") and row[1:4] == [_words(fall["seconds"]), str(fall["lowest"]), str(fall["depth"])]
            assert row[4] == _timing(fall) + (f" {NEAR}" if "near_gap" in fall else "")
        assert _text(tab, "#readings-section").count(LINE) == 1
        letters = tab.js("[...document.querySelectorAll('#scale-chart [data-fall]')].map(e => e.textContent)")
        assert letters == [f"{k}{'*' if 'near_gap' in fall else ''}" for k, fall in enumerate(falls, 1)]
        assert ("* near missing signal" in _text(tab, "#trace-note")) == any("near_gap" in fall for fall in falls)


@browser
def test_a_fall_in_the_list_leads_to_the_trace(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1488")
    tab.click("#falls tbody tr:nth-child(2) button")
    fall = _falls("1488")[1]
    assert tab.js("[window.highlighted.start, window.highlighted.end]") == [fall["start"], fall["end"]]
    tab.js(f"setCursor({fall['start'] + 5})")
    assert "fall 2" in _text(tab, "#readout")


@browser
def test_an_alert_near_a_gap_says_so(site: Site, tab: Browser) -> None:  # noqa: F811
    record_id, k = next((i, k) for i in shown_ids() for k, a in enumerate(record(i)["alerts"]) if a.get("near_gap"))
    _show(tab, site, record_id)
    assert NEAR in tab.js(f"document.querySelector('#alerts [data-alert=\"{k}\"]').textContent")


@browser
def test_no_page_part_names_a_type(site: Site, tab: Browser) -> None:  # noqa: F811
    parts = "['trace-section', 'alerts-section', 'readings-section', 'compare', 'ask'].map(id => document.getElementById(id).textContent).join(' ')"
    for record_id in ("1488", "1382", "1014"):
        _show(tab, site, record_id)
        assert not TYPES.search(tab.js(parts))
        tab.click("#report-open")
        sheet = tab.js("document.getElementById('sheet').textContent")
        assert not TYPES.search(sheet) and LINE in sheet
        assert all(f"{f['lowest']} (−{f['depth']})" in sheet for f in _falls(record_id))
        tab.click("#report-close")
        tab.click("#replay-open")
        tab.wait("document.getElementById('replay-bar').dataset.minute")
        tab.js("pause(); showMinute(45)")
        assert not TYPES.search(tab.js(parts))
    tab.open(site.url + "practice.html", READY)
    assert not TYPES.search(tab.js("document.getElementById('main').textContent"))


@browser
def test_the_types_named_by_the_model_carry_a_warning(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1488")
    assert tab.js(f"{SEEN}('#model-types')") and "does not name" in _text(tab, "#model-types")


@browser
def test_a_clinician_may_choose_a_type_and_sees_no_answer(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.open(site.url + "study.html", READY)
    first = choose()["study"][0]
    tab.js("setCursor(300); setPoint(); setCursor(380); setPoint()")
    tab.js("document.querySelector('#sort input[value=contraction]').click(); setCursor(290); setPoint(); setCursor(350); setPoint()")
    assert tab.js("document.querySelectorAll('#my-marks select').length") == 1  # falls only
    options = tab.js("[...document.querySelector('#my-marks select').options].map(o => o.textContent)")
    assert options == ["no type", "early", "late", "variable", "prolonged", "other"]
    assert tab.js("document.querySelector('#my-marks select').value") == ""
    tab.js("(() => { const s = document.querySelector('#my-marks select'); s.value = 'late'; s.dispatchEvent(new Event('change', { bubbles: true })) })()")
    assert tab.js(f"answers['{first}'].falls") == [[300, 380, "late"]]
    again = tab.js("readFile(JSON.stringify({ format: FORMAT, recordings: answers }))")
    assert again[first]["falls"] == [[300, 380, "late"]] and tab.js("document.querySelector('#my-marks select').value") == "late"
    assert not re.search(r"\b(right|wrong|correct|code says)\b", _text(tab, "#my-marks"))


def test_the_rule_for_a_type_is_only_in_the_accuracy_script() -> None:
    found = [p.name for p in (repo_root() / "viewer").glob("*.py") if "fall_kind" in p.read_text()]
    assert found == [] and "def fall_kind" in (repo_root() / "scripts" / "measure_accuracy.py").read_text()


@browser
def test_the_facts_of_a_fall_fit_on_a_phone_and_on_the_report(site: Site) -> None:  # noqa: F811
    with Browser(390, 844, phone=True) as phone:
        for record_id in ("2020", "1359"):
            _show(phone, site, record_id)
            assert phone.js("(() => { const f = document.getElementById('falls'); return f.scrollWidth <= f.clientWidth })()"), record_id
    with Browser(1360, 900) as tab:
        _show(tab, site, "1359")
        tab.click("#report-open")
        assert tab.js("(() => { const right = document.querySelector('#sheet table').getBoundingClientRect().right + 1; return [...document.querySelectorAll('#sheet .report-falls li')].every(e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().right <= right }) })()")
