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


def test_no_page_error(tab: Browser) -> None:
    assert tab.problems() == []
