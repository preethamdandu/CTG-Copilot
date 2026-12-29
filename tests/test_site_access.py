"""Every page on a phone, by keyboard, and in light and dark mode."""

import json
from collections.abc import Iterator

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import shown_ids
from tests.test_site_pages import PAGES

pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")
TARGETS = {name: name for name in PAGES} | {"index.html": "index.html#1488"}
READY = "document.readyState === 'complete' && (!document.getElementById('reading') || document.body.dataset.ready === 'yes')"

# Text whose contrast with the nearest solid background is below 4.5 to 1.
WEAK_TEXT = """(() => {
  const parse = (c) => c.match(/[\\d.]+/g).map(Number);
  const light = (c) => { const [r, g, b] = parse(c).map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const back = (e) => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if ((parse(c)[3] ?? 1) === 1) return c; } return "rgb(255, 255, 255)"; };
  const weak = [];
  let seen = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const e = walk.currentNode.parentElement;
    if (!walk.currentNode.data.trim() || e.closest("script, style, option") || !e.checkVisibility()) continue;
    seen += 1;
    const style = getComputedStyle(e);
    const [a, b] = [light(e.namespaceURI.endsWith("svg") ? style.fill : style.color), light(back(e))].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05);
    if (ratio < 4.5) weak.push([walk.currentNode.data.trim().slice(0, 40), +ratio.toFixed(2)]);
  }
  return [seen, weak];
})()"""


# Open each recording in turn and list the table texts that are wider than their own cell,
# measured on the text itself, with the usual font and with a wide one.
EVERY_RECORDING = """(async () => {
  const wide = [];
  const rule = document.head.appendChild(document.createElement('style'));
  const fonts = ['', '.readings { font-family: Verdana, "DejaVu Sans", sans-serif }'];
  for (const id of IDS) {
    location.hash = id;
    while (document.getElementById('record-name').textContent !== `Record ${id}` || document.body.dataset.ready !== 'yes') {
      await new Promise((done) => setTimeout(done, 5));
    }
    for (const font of fonts) {
      rule.textContent = font;
      for (const cell of document.querySelectorAll('#readings th, #readings td')) {
        const range = document.createRange();
        range.selectNodeContents(cell);
        const over = Math.max(0, ...[...range.getClientRects()].map((r) => r.right)) - cell.getBoundingClientRect().right;
        if (cell.textContent.trim() && over > 0.5) wide.push([id, cell.textContent.trim(), Math.round(over)]);
      }
    }
  }
  return wide;
})()"""


@pytest.fixture(scope="module")
def site() -> Iterator[Site]:
    with Site() as running:
        yield running


@pytest.fixture(scope="module")
def tab() -> Iterator[Browser]:
    with Browser() as browser:
        yield browser


@pytest.fixture(scope="module")
def phone() -> Iterator[Browser]:
    with Browser(320, 700, phone=True) as browser:
        yield browser


def _open_details(tab: Browser) -> None:
    tab.js("document.querySelectorAll('details').forEach(d => { d.open = true })")
    tab.js("const r = document.getElementById('reading'); if (r) r.hidden = false; true")
    if tab.js("Boolean(document.getElementById('self'))"):
        # Both the form and, after it is skipped, everything that the code found.
        tab.js("document.getElementById('skip-self').click(); document.querySelectorAll('details').forEach(d => { d.open = true }); document.getElementById('ask').hidden = false; document.getElementById('compare').hidden = false; true")


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_text_has_enough_contrast(site: Site, tab: Browser, name: str, dark: bool) -> None:
    tab.scheme(dark)
    tab.open(site.url + TARGETS[name], READY)
    _open_details(tab)
    seen, weak = tab.js(WEAK_TEXT)
    assert seen > 20 and weak == []


@pytest.mark.parametrize("name", PAGES)
def test_a_small_phone_never_scrolls_the_page_sideways(site: Site, phone: Browser, name: str) -> None:
    phone.open(site.url + TARGETS[name], READY)
    _open_details(phone)
    # A wide font too: phones do not all have the same one.
    phone.js("document.querySelectorAll('main [hidden]').forEach(e => { e.hidden = false }); true")
    phone.js("const s = document.createElement('style'); s.textContent = 'body { font-family: Verdana, \"DejaVu Sans\", sans-serif }'; document.head.append(s); true")
    assert phone.js("[innerWidth, document.documentElement.scrollWidth]") == [320, 320]
    small = phone.js(
        "[...document.querySelectorAll('.site a, summary, form button, #alerts button, .tools button, input[type=file]')].filter(e => e.checkVisibility())"
        ".map(e => [e.textContent.trim(), e.getBoundingClientRect().height]).filter(([, h]) => h < 24)"
    )
    assert small == []


@pytest.mark.parametrize("name", PAGES)
def test_the_keyboard_reaches_the_content_and_shows_where_it_is(site: Site, tab: Browser, name: str) -> None:
    tab.open(site.url + TARGETS[name], READY)
    where = "[document.activeElement.className, document.activeElement.textContent.trim(), getComputedStyle(document.activeElement).outlineStyle]"
    tab.key("Tab", 9)
    first = tab.js(where)
    assert first[0] == "skip" and first[2] != "none"
    assert tab.js("document.activeElement.getBoundingClientRect().left") == 0
    names = []
    for _ in range(7):
        tab.key("Tab", 9)
        _class, text, outline = tab.js(where)
        names.append(text)
        assert outline != "none"
    assert names == ["Recordings", "Practice", "Open your own", "Definitions", "Results", "How it works", "Clinician study"]


@pytest.mark.parametrize("width", [320, 390, 600, 1360])
def test_no_reading_runs_into_the_next_column_on_any_recording(site: Site, width: int) -> None:
    with Browser(width, 800, phone=width < 1000) as tab:
        tab.open(site.url + "index.html#1488", READY)
        tab.click("#self")
        wide = tab.js(EVERY_RECORDING.replace("IDS", json.dumps(shown_ids())))
        assert wide == []


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_row_names_stay_fixed_while_the_table_scrolls_on_a_phone(site: Site, phone: Browser, dark: bool) -> None:
    phone.scheme(dark)
    phone.open(site.url + "index.html#1488", READY)
    phone.click("#self")
    box = "document.getElementById('readings')"
    hint = "document.getElementById('scroll-hint')"
    more = "document.querySelector('.readings-frame').classList.contains('more')"
    assert phone.js(f"{hint}.checkVisibility() && {hint}.textContent.includes('sideways')") and phone.js(more)
    before = phone.js("[...document.querySelectorAll('#readings tbody th')].map(e => e.getBoundingClientRect().left)")
    phone.js(f"{box}.scrollLeft = 150")
    phone.wait(f"{box}.scrollLeft === 150")
    after = phone.js("[...document.querySelectorAll('#readings tbody th')].map(e => e.getBoundingClientRect().left)")
    assert before == after
    # The name is on top of the cells that move under it.
    assert phone.js(
        "[...document.querySelectorAll('#readings tbody th')].every(e => { e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect();"
        "return e.contains(document.elementFromPoint(r.right - 4, r.top + r.height / 2)) })"
    )
    phone.js(f"{box}.scrollLeft = 5000")
    phone.wait(f"!{more}")
    assert phone.js(f"{box}.clientWidth") > 2 * phone.js("document.querySelector('#readings tbody th').offsetWidth")


def test_a_wide_screen_has_no_scroll_hint(site: Site, tab: Browser) -> None:
    tab.open(site.url + "index.html#1488", READY)
    tab.click("#self")
    assert not tab.js("document.getElementById('scroll-hint').checkVisibility()")


def test_the_skip_link_goes_past_the_list_and_keeps_the_recording(site: Site, tab: Browser) -> None:
    tab.open(site.url + "index.html#1488", READY)
    tab.key("Tab", 9)
    tab.key("Enter", 13, "\r")
    tab.key("Tab", 9)
    assert tab.js("document.activeElement.id") == "self"
    assert tab.js("document.getElementById('record-name').textContent") == "Record 1488"


def test_the_whole_page_can_be_used_with_the_keyboard(site: Site, tab: Browser) -> None:
    """Tab goes from the switch through the trace and the form to the answers."""
    tab.open(site.url + "index.html#1198", READY)
    tab.js("document.getElementById('self').focus()")
    seen = []
    for _ in range(10):
        tab.key("Tab", 9)
        seen.append(tab.js("[document.activeElement.id || document.activeElement.name || document.activeElement.className.baseVal, getComputedStyle(document.activeElement).outlineStyle !== 'none']"))
    assert [name for name, _ in seen][:5] == ["speed", "scale-scroll", "window", "replay-open", "caliper"]
    assert all(outline for _name, outline in seen)
    tab.js("document.querySelector('#ask input[name=category]').click(); document.querySelector('#ask button[type=submit]').focus()")
    tab.key("Enter", 13, "\r")
    assert tab.js("document.activeElement.id") == "compare-title"
    tab.js("document.querySelector('#alerts button').focus()")
    tab.key("Enter", 13, "\r")
    assert tab.js("window.highlighted.start") >= 0
