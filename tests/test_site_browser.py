"""The website in a real Chrome, on the same paths as the public site."""

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import index, record

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
READY = "document.body.dataset.ready === 'yes'"


@pytest.fixture(scope="module")
def site():
    with Site() as running:
        yield running


@pytest.fixture(scope="module")
def tab():
    with Browser() as running:
        yield running


def _show(tab: Browser, site: Site, record_id: str) -> None:
    tab.open(f"{site.url}#{record_id}", READY)


def test_only_the_opened_recording_is_loaded(site: Site, tab: Browser) -> None:
    before = len(tab.requests())
    _show(tab, site, "1417")
    loaded = [url for url in tab.requests()[before:] if "/records/" in url]
    assert loaded == [f"{site.url}records/index.js", f"{site.url}records/1417.js"]
    tab.click("a[href='#1004']")
    tab.wait("document.getElementById('record-name').textContent.includes('1004')")
    assert tab.requests()[-1] == f"{site.url}records/1004.js"


def test_the_list_has_all_recordings_in_three_groups(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    ids = tab.js("[...document.querySelectorAll('#records a')].map(a => a.hash.slice(1))")
    assert ids == [row["record_id"] for row in sorted(index(), key=lambda row: (row["problem"] is not None))]
    assert tab.js("[...document.querySelectorAll('#records h2')].map(h => h.textContent)") == [
        "With a v7 category (10)", "Readings only (129)", "Could not be processed (13)",
    ]


def test_a_recording_without_a_v7_category_says_readings_only(site: Site, tab: Browser) -> None:
    _show(tab, site, "1004")
    assert "Readings only" in tab.js("document.querySelector('main').innerText")
    assert tab.js("[...document.querySelectorAll('.v7')].every(e => e.hidden)")
    _show(tab, site, "1417")
    assert tab.js("[...document.querySelectorAll('.v7')].every(e => !e.hidden)")
    assert tab.js("document.getElementById('category').textContent.toLowerCase()") == record("1417")["v7"]["category"]


def test_a_recording_that_could_not_be_processed_gives_the_reason(site: Site, tab: Browser) -> None:
    row = next(row for row in index() if row["problem"])
    _show(tab, site, row["record_id"])
    assert row["problem"] in tab.js("document.querySelector('main').innerText")
    assert tab.js("document.getElementById('reading').hidden")


ROWS = {
    "Baseline": "baseline", "Variability (estimate)": "variability", "Accelerations": "accelerations",
    "Variable decelerations": "variable", "Early decelerations": "early", "Late decelerations": "late",
    "Prolonged decelerations": "prolonged", "Contractions": "contractions", "Missing signal": "missing",
}


def _expected(field: str, column: dict) -> str:
    value = column[field]
    if value is None:
        return "cannot assess"
    text = f"{value:.1f}" if f"{field}_range" in column else f"{value:g}"
    if field == "missing":
        return f"{text}%"
    return f"{text} {column[f'{field}_range']}" if f"{field}_range" in column else text


@pytest.mark.parametrize("record_id", ["1417", "1218", "1047", "1488"])
def test_the_readings_table_shows_the_saved_readings(site: Site, tab: Browser, record_id: str) -> None:
    _show(tab, site, record_id)
    data = record(record_id)
    rows = tab.js("[...document.querySelectorAll('#readings tbody tr')].map(r => [...r.children].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
    assert [row[0].removesuffix(" bpm") for row in rows] == list(ROWS)
    for row in rows:
        field = ROWS[row[0].removesuffix(" bpm")]
        assert row[1:] == [_expected(field, column) for column in [*data["columns"], data["hour"]]]


def test_the_table_states_its_limits_in_words(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    text = tab.js("document.getElementById('readings-section').innerText")
    for part in ("10th to 90th percentile", "lower than the eye", "half or more", "FIGO 2015", "more than 50 minutes"):
        assert part in text


def test_clicking_a_reading_highlights_that_part_of_the_trace(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    data = record("1488")
    column = next(k for k, c in enumerate(data["columns"]) if c["variable"])
    tab.click(f"#readings button[data-field='variable'][data-column='{column}']")
    state = tab.js("window.highlighted")
    first = 600 * column
    assert (state["start"], state["end"]) == (first, first + 600)
    assert state["marks"] == [m for m in data["marks"] if m["kind"] == "variable" and first <= m["start"] < first + 600]
    drawn = tab.js("document.getElementById('trace').layout.shapes.filter(s => s.name === 'highlight').map(s => [s.x0, s.x1])")
    assert [first / 60 - 60, first / 60 - 50] in drawn and len(drawn) == 1 + len(state["marks"])
    assert "variable decelerations" in tab.js("document.getElementById('highlight-note').innerText").lower()
    tab.click(f"#readings button[data-field='variable'][data-column='{column}']")
    assert tab.js("window.highlighted") is None


def test_the_table_works_with_the_keyboard(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    assert tab.js("document.querySelectorAll('#readings button[tabindex=\"0\"]').length") == 1
    tab.js("document.querySelector('#readings button[tabindex=\"0\"]').focus()")
    tab.key("ArrowRight", 39)
    tab.key("ArrowDown", 40)
    assert tab.js("[document.activeElement.dataset.field, document.activeElement.dataset.column]") == ["variability", "1"]
    tab.key("Enter", 13, "\r")
    assert tab.js("window.highlighted.start") == 600
    tab.key("Escape", 27)
    assert tab.js("window.highlighted") is None


@pytest.fixture(scope="module")
def phone():
    with Browser(390, 844, phone=True) as running:
        yield running


def test_a_phone_never_scrolls_sideways(site: Site, phone: Browser) -> None:
    for record_id in ("1488", "1004", "1356"):
        _show(phone, site, record_id)
        assert phone.js("document.documentElement.scrollWidth") == 390


def test_no_page_error(tab: Browser, phone: Browser) -> None:
    assert tab.problems() == phone.problems() == []
