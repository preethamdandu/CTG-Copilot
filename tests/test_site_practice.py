"""The practice round in a real Chrome. All answers here are invented for the test."""

import json

import pytest

from scripts.choose_sets import choose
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
