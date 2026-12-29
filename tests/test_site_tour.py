"""The short tour: offered once, easy to skip, short enough for 30 seconds, and usable by keyboard."""

import pytest

from tests.browser import CHROME, Browser, Site
from tests.test_site_browser import READY, SEEN, _text

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
OFFER = f"{SEEN}('#tour')"


def _offered(tab: Browser, site: Site) -> bool:
    tab.open(site.url + "how.html", "document.readyState === 'complete'")
    tab.open(site.url + "index.html", READY)
    return bool(tab.js(OFFER))


@pytest.mark.parametrize("phone", [False, True])
def test_the_tour_can_be_skipped_once_and_for_all(phone: bool) -> None:
    with Site() as site, Browser(390 if phone else 1360, 844, phone=phone) as tab:
        assert _offered(tab, site)
        assert tab.js("document.getElementById('tour').getBoundingClientRect().height") < 844 * 0.2
        assert tab.js("document.activeElement === document.body")  # it does not take the focus
        tab.click("#tour-skip")
        assert not tab.js(OFFER) and not _offered(tab, site)
        assert tab.js("Object.entries(localStorage)") == [["tour-seen", "yes"]]
        tab.click("#tour-again")
        assert tab.js(OFFER) and "1 of" in _text(tab, "#tour")


def test_the_tour_is_short_and_works_with_the_keyboard() -> None:
    with Site() as site, Browser(1360, 900) as tab:
        assert _offered(tab, site)
        tab.click("#tour-next")
        words, seen = 0, []
        for _ in range(9):
            text = _text(tab, "#tour-text")
            words += len(text.split())
            seen.append(text)
            assert tab.js("document.activeElement.id") == "tour-text"
            box = tab.js("(() => { const r = document.querySelector('.toured').getBoundingClientRect(); return [r.top, r.bottom, innerHeight - document.getElementById('tour').offsetHeight] })()")
            assert box[0] < box[2] and box[1] > 0  # the part it talks about is in view, above the bar
            if tab.js("document.getElementById('tour-next').textContent") == "Done":
                break
            tab.key("Tab", 9)
            tab.key("Enter", 13, "\r")
        assert 3 <= len(seen) == len(set(seen)) <= 5 and words <= 85
        tab.key("Escape", 27)
        assert not tab.js(OFFER) and not tab.js("Boolean(document.querySelector('.toured'))")
        assert not _offered(tab, site)


def test_the_page_works_when_the_browser_blocks_storage() -> None:
    with Site() as site, Browser(1360, 900) as tab:
        tab.call("Page.enable")
        tab.call("Page.addScriptToEvaluateOnNewDocument", source="Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked') } })")
        assert _offered(tab, site)
        tab.click("#tour-skip")
        assert not tab.js(OFFER) and tab.problems() == []


@pytest.mark.parametrize("phone", [False, True])
def test_the_offer_is_in_the_page_and_never_over_the_trace(phone: bool) -> None:
    with Site() as site, Browser(390 if phone else 1360, 844, phone=phone) as tab:
        assert _offered(tab, site)
        assert tab.js("getComputedStyle(document.getElementById('tour')).position") == "static"
        apart = "(() => { const a = document.getElementById('tour').getBoundingClientRect(), b = document.getElementById('trace-section').getBoundingClientRect(); return a.bottom <= b.top })()"
        assert tab.js(apart)
        tab.js("document.getElementById('trace-section').scrollIntoView()")
        assert tab.js(apart)
