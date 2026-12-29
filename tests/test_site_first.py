"""Returns inside long falls, "Look at first" and the words about low variability, on the pages. Rules: docs/display_rules.md, 15 and 16."""

import re

import pytest

from ctg.config import repo_root
from tests.browser import CHROME, Browser, Site
from tests.site_files import WEB, index, record, shown_ids
from tests.test_display import both, long_fall
from tests.test_measure import put, rate
from tests.test_site_browser import READY, SEEN, _show, _text, site, tab  # noqa: F401 - fixtures
from tests.test_site_variability import show

needs_chrome = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
NOTE = "This order is a choice of this site. It is not a diagnosis, and a recording without it is not shown to be normal."
ONE, TWO = "with 1 short return to the baseline", "with 2 short returns to the baseline"
HEADS = "[...document.querySelectorAll('#alerts h3')].map(e => e.textContent)"


def _words(tab: Browser, selector: str) -> str:  # noqa: F811
    return " ".join(_text(tab, selector).split())


@needs_chrome
def test_a_long_fall_with_returns_is_not_called_one_fall(site: Site, tab: Browser) -> None:  # noqa: F811
    for returns, words in (((1100, 1108),), ONE), (((1060, 1068), (1130, 1138)), TWO):
        show(tab, site, both(long_fall(*returns))[1])
        for place in ("#alerts", "#sheet"):
            text = _words(tab, place)
            assert re.search(rf"Low for 4 min \d+ s in all, {words}, lowest \d+ bpm", text) and "Fall of 4 min" not in text, text
            tab.click("#report-open")
    show(tab, site, both(long_fall())[1])
    assert "Fall of 4 min" in _words(tab, "#alerts") and "in all" not in _words(tab, "#alerts")


@needs_chrome
def test_the_replay_uses_the_same_words(site: Site, tab: Browser) -> None:  # noqa: F811
    fhr = long_fall((1100, 1108), length=700, depth=-60)
    show(tab, site, both(fhr, minutes=25)[1])
    text = _words(tab, "#alerts .now")
    assert re.search(rf"\d+ bpm, low for 8 min \d+ s in all, {ONE}", text), text
    assert tab.js(HEADS)[0] == "Happening now"
    record_id = next(i for i in shown_ids() if any(a.get("returns") and a["end"] < 3300 for a in record(i)["alerts"]))
    _show(tab, site, record_id)
    whole = [a for a in tab.js("[...document.querySelectorAll('#alerts .what')].map(e => e.textContent)") if "in all" in a]
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    tab.js("(async () => { pause(); await showMinute(60) })()")
    assert whole and whole == [a for a in tab.js("[...document.querySelectorAll('#alerts .what')].map(e => e.textContent)") if "in all" in a]


@needs_chrome
@pytest.mark.parametrize("phone", [False, True])
def test_look_at_first_stands_above_with_its_note(site: Site, phone: bool) -> None:  # noqa: F811
    record_id = next(i for i in shown_ids() if (g := record(i)["alert_groups"])["first"] and g["heart"])
    with Browser(390 if phone else 1360, 844, phone=phone) as tab:  # noqa: F811
        _show(tab, site, record_id)
        assert tab.js(HEADS)[:2] == ["Look at first", "Heart rate and contractions"]
        assert NOTE in _words(tab, "#alerts .first") and tab.js(f"{SEEN}('#alerts .first')")
        shown = tab.js("[...document.querySelectorAll('#alerts [data-alert]')].map(e => +e.dataset.alert)")
        assert sorted(shown) == list(range(len(record(record_id)["alerts"])))
        assert tab.js("[...document.querySelectorAll('#alerts .first [data-alert]')].map(e => +e.dataset.alert)") == [line["main"] for line in record(record_id)["alert_groups"]["first"]]
        assert not tab.js("Boolean(document.querySelector('#alerts .first details'))") and not tab.js(f"{SEEN}('#no-alerts')")
        tab.click("#report-open")
        sheet = _words(tab, "#sheet")
        assert sheet.index("Look at first") < sheet.index("Heart rate and contractions") and NOTE in sheet
        assert tab.js("document.documentElement.scrollWidth <= innerWidth") and tab.problems() == []


@needs_chrome
def test_only_an_alert_to_look_at_first_does_not_say_that_nothing_was_met(site: Site, tab: Browser) -> None:  # noqa: F811
    data = both(put(rate((60, 92), swing=6), 0, 1, 0))[1]
    assert data["alert_groups"]["first"] and not data["alert_groups"]["heart"]
    show(tab, site, data)
    assert not tab.js(f"{SEEN}('#no-alerts')")
    tab.click("#report-open")
    assert "None" not in _words(tab, "#sheet .two")


@needs_chrome
def test_the_filter_lists_the_recordings_to_look_at_first(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    wanted = {row["record_id"] for row in index() if record(row["record_id"])["alert_groups"]["first"]}
    assert tab.js("[...document.querySelectorAll('#filter option')].map(o => o.textContent)")[1] == f"look at first ({len(wanted)})"
    tab.js("(() => { const f = document.getElementById('filter'); f.value = 'first'; f.dispatchEvent(new Event('change')) })()")
    ids = tab.js("[...document.querySelectorAll('#pick option')].map(o => o.value)")
    assert wanted <= set(ids) and len(set(ids) - wanted) <= 1  # the open one stays in the list


@needs_chrome
def test_low_variability_says_beside_the_alert_that_the_estimate_reads_low(site: Site, tab: Browser) -> None:  # noqa: F811
    show(tab, site, both(rate((60, 140), swing=1))[1])
    near = _words(tab, "#alerts .first")
    for part in ("10th to 90th percentile", "about 60%", "may be judged normal by eye"):
        assert part in near, part
    assert _words(tab, "#alerts").count("about 60%") == 1
    tab.click("#report-open")
    assert "about 60%" in _words(tab, "#sheet")
    show(tab, site, both(rate((60, 140), swing=6))[1])
    assert "about 60%" not in _words(tab, "#alerts")


def test_the_pages_and_documents_say_the_same() -> None:
    page = " ".join((WEB / "definitions.html").read_text().split())
    for part in ("Low for 3 min 1 s in all, with 2 short returns to the baseline", "10th to 90th percentile", "about 60%", "may be judged normal by eye", "Look at first"):
        assert part in page, part
    note = " ".join((repo_root() / "docs" / "accuracy_rules.md").read_text().split())
    assert "13 of 50" in note and "until clinicians' variability answers" in note


