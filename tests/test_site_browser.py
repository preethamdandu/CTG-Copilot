"""The website in a real Chrome, on the same paths as the public site."""

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import index, record, shown_ids

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
READY = "document.body?.dataset.ready === 'yes'"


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
    tab.wait(f"document.getElementById('record-name')?.textContent.includes('1004') && {READY}")
    assert [url for url in tab.requests() if "/records/" in url][-1] == f"{site.url}records/1004.js"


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


FLAG = "possible prolonged, check trace"


def _expected(field: str, column: dict, flags: list[dict]) -> str:
    value = column[field]
    first, last = (60 * (column[side] + 60) for side in ("from", "to"))
    if field == "prolonged" and any(first <= part["start"] < last for part in flags):
        return FLAG if value == 0 else f"{'cannot assess' if value is None else value} {FLAG}"
    if value is None:
        return "cannot assess"
    text = f"{value:.1f}" if f"{field}_range" in column else f"{value:g}"
    if field == "missing":
        return f"{text}%"
    return f"{text} {column[f'{field}_range']}" if f"{field}_range" in column else text


@pytest.mark.parametrize("record_id", ["1417", "1218", "1047", "1488", "1077"])
def test_the_readings_table_shows_the_saved_readings(site: Site, tab: Browser, record_id: str) -> None:
    _show(tab, site, record_id)
    data = record(record_id)
    rows = tab.js("[...document.querySelectorAll('#readings tbody tr')].map(r => [...r.children].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
    assert [row[0].removesuffix(" bpm") for row in rows] == list(ROWS)
    for row in rows:
        field = ROWS[row[0].removesuffix(" bpm")]
        assert row[1:] == [_expected(field, column, data["possible_prolonged"]) for column in [*data["columns"], data["hour"]]]


def test_the_table_states_its_limits_in_words(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    read = "document.getElementById('readings-section').innerText"
    # Only two notes are open: the possible prolonged deceleration and "cannot assess".
    assert tab.js("document.querySelectorAll('#readings-section .facts > li').length") == 2
    text = tab.js(read)
    for part in ("half or more", "FIGO 2015", "display check by this site, not a FIGO rule", "15 seconds or less", "over 3 minutes"):
        assert part in text
    hidden = ("10th to 90th percentile", "lower than the eye", "more than 50 minutes", "baseline of the whole hour")
    assert not any(part in text for part in hidden)
    tab.click("#measured summary")
    assert "How these are measured" in tab.js(read) and all(part in tab.js(read) for part in hidden)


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


@pytest.mark.parametrize("position", [4, 6])
def test_the_possible_prolonged_flag_highlights_the_whole_low_part(site: Site, tab: Browser, position: int) -> None:
    _show(tab, site, "1488")
    (part,) = record("1488")["possible_prolonged"]
    button = f"#readings button[data-field='prolonged'][data-column='{position}']"
    label = tab.js(f"document.querySelector(\"{button}\").getAttribute('aria-label')")
    assert FLAG in label and "0" not in label.split(":")[1]
    tab.click(button)
    assert tab.js("window.highlighted.marks") == [part]
    assert "possible prolonged deceleration" in tab.js("document.getElementById('highlight-note').innerText")
    drawn = tab.js("document.getElementById('trace').layout.shapes.filter(s => s.name === 'highlight').map(s => [s.x0 * 60, s.x1 * 60])")
    assert any(abs(a + 3600 - part["start"]) < 0.01 and abs(b + 3600 - part["end"]) < 0.01 for a, b in drawn)
    seen = tab.js(
        "(() => { const f = document.getElementById('scale-scroll').getBoundingClientRect();"
        "return [...document.querySelectorAll('#scale-chart .chosen')].map(e => e.getBoundingClientRect())"
        ".some(r => r.left >= f.left && r.left < f.right && r.width < f.width) })()"
    )
    assert seen


def test_the_readings_and_traces_come_first_then_v7_then_background_and_outcome(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    parts = ("self", "v7-below", "readings", "trace", "scale-scroll", "category", "reasons", "words", "background", "outcome")
    tops = [tab.js(f"document.getElementById('{part}').getBoundingClientRect().top") for part in parts]
    assert tops[:7] == sorted(tops[:7]) and tops[7] >= tops[5] and tops[8] > max(tops[6:8]) and tops[9] >= tops[8]
    assert "further down" in tab.js("document.getElementById('v7-below').innerText")
    tab.click("#v7-below button")
    assert tab.js("location.hash") == "#1488" and tab.js("document.activeElement.id") == "v7-title"
    assert 0 <= tab.js("document.getElementById('v7-title').getBoundingClientRect().top") < 400
    _show(tab, site, "1004")
    assert not tab.js("document.getElementById('v7-below').checkVisibility()")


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


LINES = """(kind => [...document.querySelectorAll('#scale-chart line.' + kind)].map(l => l.getBoundingClientRect())
    .map(r => kind === 'minute' ? r.x : r.y))"""


@pytest.mark.parametrize("speed", [1, 2, 3])
def test_the_standard_scale_keeps_its_ratio(site: Site, tab: Browser, speed: int) -> None:
    _show(tab, site, "1488")
    assert tab.js("document.querySelector('#speed input:checked').value") == "1"
    tab.click(f"#speed input[value='{speed}']")
    minutes, twenties = tab.js(f"{LINES}('minute')"), tab.js(f"{LINES}('twenty')")
    assert len(minutes) == 61
    minute = (minutes[-1] - minutes[0]) / 60
    twenty_bpm = abs(twenties[-1] - twenties[0]) / (len(twenties) - 1)
    assert minute == pytest.approx(speed * twenty_bpm, rel=1e-3)
    assert twenty_bpm == pytest.approx(96 / 2.54, rel=1e-3)
    assert f"{speed} cm/min" in tab.js("document.getElementById('scale-text').innerText")
    assert "20 bpm/cm" in tab.js("document.getElementById('scale-text').innerText")


def test_the_heart_rate_is_drawn_on_the_grid(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    fhr = record("1417")["trace"]["fhr"]
    second = next(k for k, v in enumerate(fhr) if v is not None and k % 60 == 0 and k > 0)
    point = tab.js(f"""(() => {{
        const at = document.querySelector('#scale-chart path.rate').getAttribute('d').match(/[ML][^ML]+/g)
            .map(p => p.slice(1).split(' ').map(Number));
        const k = {sum(v is not None for v in fhr[:second])};
        const x = +document.querySelectorAll('#scale-chart line.minute')[{second // 60}].getAttribute('x1');
        const y = [...document.querySelectorAll('#scale-chart line.twenty')].map(l => [+l.dataset.bpm, +l.getAttribute('y1')]);
        return [at[k][0] - x, y[0][0] + (at[k][1] - y[0][1]) / (y[1][1] - y[0][1]) * (y[1][0] - y[0][0])];
    }})()""")
    assert point[0] == pytest.approx(0, abs=0.1) and point[1] == pytest.approx(fhr[second], abs=0.3)


def test_the_standard_view_scrolls_sideways_and_marks_events(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    wide, seen = tab.js("(e => [e.scrollWidth, e.clientWidth])(document.getElementById('scale-scroll'))")
    assert wide > 2 * seen
    drawn = tab.js("[...document.querySelectorAll('#scale-chart [data-kind]')].map(e => e.dataset.kind)")
    assert sorted(drawn) == sorted(m["kind"] for m in record("1488")["marks"])
    text = tab.js("document.getElementById('scale-section').innerText")
    assert "timing only, not strength" in text and "depend" in text and "screen" in text
    tab.click("#readings button[data-field='variable'][data-column='5']")
    tab.wait("document.getElementById('scale-scroll').scrollLeft > 0")
    assert tab.js("document.querySelectorAll('#scale-chart .chosen').length") == 1 + record("1488")["columns"][5]["variable"]


def test_no_strength_is_shown_for_contractions(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    assert tab.js("document.getElementById('trace').layout.yaxis2.showticklabels") is False
    assert tab.js("document.getElementById('trace').data.find(d => d.name === 'Contractions').hoverinfo") == "skip"


def test_background_is_shown_and_the_outcome_is_closed(site: Site, tab: Browser) -> None:
    missing = next(i for i in shown_ids() if record(i)["outcome"]["base_deficit"] is None)
    for record_id in ("1488", missing):
        _show(tab, site, record_id)
        background = tab.js("document.getElementById('background').innerText")
        assert f"{record(record_id)['background']['gestation_weeks']} weeks" in background
        assert "mother's pulse is not in the data" in background and "oxytocin" in background and "epidural" in background
        assert tab.js("document.getElementById('outcome').open") is False
        assert "pH" not in background
        tab.click("#outcome summary")
        outcome = tab.js("document.getElementById('outcome').innerText")
        assert f"{record(record_id)['outcome']['cord_ph']:.2f}" in outcome and "often do not match" in outcome
        assert ("not recorded" in outcome) == (None in record(record_id)["outcome"].values())
    tab.js("location.hash = '#1417'")
    tab.wait("document.getElementById('record-name')?.textContent.includes('1417') && document.body?.dataset.ready === 'yes'")
    assert tab.js("document.getElementById('outcome').open") is False


HIDDEN_UNTIL_READ = ("#category", "#scores", "#doubt", "#reasons", "#words", "#guidelines", "#outcome")
SEEN = "(s => { const e = document.querySelector(s); return Boolean(e && e.checkVisibility()); })"
CATEGORIES = ("Normal", "Suspicious", "Pathological")


def test_read_it_yourself_hides_every_answer_until_a_choice(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    assert tab.js("document.getElementById('self').checked") is False
    assert all(tab.js(f"{SEEN}('{part}')") for part in HIDDEN_UNTIL_READ)
    tab.click("#self")
    assert not any(tab.js(f"{SEEN}('{part}')") for part in HIDDEN_UNTIL_READ)
    assert tab.js(f"{SEEN}('#readings')") and tab.js(f"{SEEN}('#background')")
    listed = tab.js("document.querySelector('.side').innerText + document.getElementById('pick').innerText")
    assert not any(word in listed for word in (*CATEGORIES, "⚠"))
    tab.click("#choices button[value='suspicious']")
    assert all(tab.js(f"{SEEN}('{part}')") for part in HIDDEN_UNTIL_READ)
    assert tab.js("document.getElementById('outcome').open") is False
    both = tab.js("[...document.querySelectorAll('#compare dd')].map(e => e.innerText)")
    assert both[0] == "Suspicious" and both[1].startswith("Pathological")
    listed = tab.js("document.querySelector('.side').innerText + document.getElementById('pick').innerText")
    assert not any(word in listed for word in (*CATEGORIES, "⚠"))


def test_the_order_of_the_list_does_not_give_the_category_away(site: Site, tab: Browser) -> None:
    # The ten examples are normally listed by category.
    _show(tab, site, "1488")
    tab.click("#self")
    for part in ("#records ul:first-of-type a", "#pick optgroup:first-of-type option"):
        ids = tab.js(f"[...document.querySelectorAll('{part}')].map(e => +(e.value || e.hash.slice(1)))")
        assert len(ids) == 10 and ids == sorted(ids)


def test_the_next_recording_is_hidden_again_and_the_mode_can_be_left(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    tab.click("#self")
    tab.click("#choices button[value='cannot assess']")
    tab.js("location.hash = '#1004'")
    tab.wait(f"document.getElementById('record-name')?.textContent.includes('1004') && {READY}")
    assert not tab.js(f"{SEEN}('#outcome')") and not tab.js(f"{SEEN}('#compare')")
    tab.click("#choices button[value='normal']")
    both = tab.js("[...document.querySelectorAll('#compare dd')].map(e => e.innerText)")
    assert both[0] == "Normal" and "readings only" in both[1]
    tab.click("#self")
    assert tab.js(f"{SEEN}('#outcome')") and "Pathological" in tab.js("document.querySelector('.side').innerText")


def test_a_choice_is_not_saved_or_sent(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    tab.click("#self")
    before = len(tab.requests())
    tab.click("#choices button[value='normal']")
    assert tab.requests()[before:] == []
    assert tab.js("[localStorage.length, sessionStorage.length, document.cookie, location.search]") == [0, 0, "", ""]
    _show(tab, site, "1488")
    assert tab.js("document.getElementById('self').checked") is False


@pytest.fixture(scope="module")
def phone():
    with Browser(390, 844, phone=True) as running:
        yield running


def test_a_phone_never_scrolls_sideways(site: Site, phone: Browser) -> None:
    for record_id in ("1488", "1004", "1356"):
        _show(phone, site, record_id)
        assert phone.js("document.documentElement.scrollWidth") == 390


def test_no_request_leaves_the_site(site: Site, tab: Browser, phone: Browser) -> None:
    for browser in (tab, phone):
        urls = [url for url in browser.requests() if not url.startswith(("data:", "about:"))]
        assert urls and all(url.startswith(site.url) for url in urls)


def test_no_page_error(tab: Browser, phone: Browser) -> None:
    assert tab.problems() == phone.problems() == []
