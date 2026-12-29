"""The website in a real Chrome, on the same paths as the public site."""

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import index, record, shown_ids

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
READY = "document.body?.dataset.ready === 'yes'"
SEEN = "(s => { const e = document.querySelector(s); return Boolean(e && e.checkVisibility()); })"
TOP = "(s => document.querySelector(s).getBoundingClientRect().top + scrollY)"
NO_ALERT = "This does not mean the trace is normal."


@pytest.fixture(scope="module")
def site():
    with Site() as running:
        yield running


@pytest.fixture(scope="module")
def tab():
    with Browser() as running:
        yield running


@pytest.fixture(scope="module")
def phone():
    with Browser(390, 844, phone=True) as running:
        yield running


def _open(tab: Browser, site: Site, record_id: str = "") -> None:
    """As a new visitor finds it: "Read it yourself" is on."""
    tab.open(f"{site.url}#{record_id}" if record_id else site.url, READY)


def _show(tab: Browser, site: Site, record_id: str) -> None:
    """With "Read it yourself" turned off."""
    _open(tab, site, record_id)
    tab.click("#self")


def _text(tab: Browser, selector: str) -> str:
    return tab.js(f"document.querySelector({selector!r}).innerText")


def _go(tab: Browser, record_id: str) -> None:
    tab.js(f"location.hash = '#{record_id}'")
    tab.wait(f"document.getElementById('record-name')?.textContent.includes('{record_id}') && {READY}")


# ---- the list


def test_only_the_opened_recording_is_loaded_and_1417_is_first(site: Site, tab: Browser) -> None:
    before = len(tab.requests())
    _open(tab, site)
    assert _text(tab, "#record-name") == "Record 1417"
    loaded = [url for url in tab.requests()[before:] if "/records/" in url]
    assert loaded == [f"{site.url}records/index.js", f"{site.url}records/1417.js"]
    tab.click("a[href='#1004']")
    tab.wait(f"document.getElementById('record-name')?.textContent.includes('1004') && {READY}")
    assert [url for url in tab.requests() if "/records/" in url][-1] == f"{site.url}records/1004.js"


def test_the_list_has_all_recordings_in_three_groups(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    ids = tab.js("[...document.querySelectorAll('#records a')].map(a => a.hash.slice(1))")
    assert sorted(ids) == sorted(shown_ids())
    assert tab.js("[...document.querySelectorAll('#records h2')].map(h => h.textContent)") == [
        "With a model category (10)", "Readings only (129)", "End of the first stage not marked (10)",
    ]


@pytest.mark.parametrize("name", ["fast", "low_variability", "prolonged", "missing", "none"])
def test_a_filter_lists_the_recordings_with_that_measurement(site: Site, tab: Browser, name: str) -> None:
    _show(tab, site, "1417")
    wanted = sorted(row["record_id"] for row in index() if name in row["filters"])
    option = tab.js(f"document.querySelector('#filter option[value={name}]').textContent")
    assert option.endswith(f"({len(wanted)})") and wanted
    tab.js(f"(e => {{ e.value = '{name}'; e.dispatchEvent(new Event('change', {{bubbles: true}})) }})(document.getElementById('filter'))")
    assert sorted(tab.js("[...document.querySelectorAll('#records a')].map(a => a.hash.slice(1))")) == wanted
    assert _text(tab, "#record-name") == "Record 1417"


def test_an_unmarked_recording_says_which_hour_it_shows(site: Site, tab: Browser) -> None:
    _show(tab, site, "1356")
    assert _text(tab, "#which-hour") == "End of the first stage not marked: this is the last hour of the recording."
    assert "end of the recording" in _text(tab, "#trace-section")
    _go(tab, "1004")
    assert _text(tab, "#which-hour") == "The last hour of the first stage of labour."


# ---- order


def test_the_order_of_the_page(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    parts = ("#record-name", "#background-line", "#scale-scroll", "#overview", "#alerts", "#readings", "#category", "#outcome", "#second")
    tops = [tab.js(f"{TOP}('{part}')") for part in parts]
    assert tops == sorted(tops) and len(set(tops)) == len(tops)
    line = _text(tab, "#background-line")
    for word in ("weeks", "parity", "fever", "meconium", "induced", "other risks"):
        assert word in line
    assert "pH" not in line


def test_on_a_phone_the_trace_starts_within_a_screen_and_a_half(site: Site, phone: Browser) -> None:
    for record_id in ("1417", "1356", "2042"):
        _open(phone, site, record_id)
        assert phone.js(f"{TOP}('#scale-chart')") < 1.5 * 844


def test_a_phone_never_scrolls_sideways(site: Site, phone: Browser) -> None:
    for record_id in ("1488", "1004", "1356"):
        _open(phone, site, record_id)
        assert phone.js("document.documentElement.scrollWidth") == 390
        phone.click("#self")
        assert phone.js("document.documentElement.scrollWidth") == 390


# ---- the trace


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
    assert _text(tab, "#scale-text") == f"{speed} cm/min · 20 bpm/cm"


POINTS = """((path, k) => {
    const at = document.querySelector('#scale-chart path.' + path).getAttribute('d').match(/[ML][^ML]+/g).map(p => p.slice(1).split(' ').map(Number))[k];
    const y = [...document.querySelectorAll('#scale-chart line.twenty')].map(l => [+l.dataset.bpm, +l.getAttribute('y1')]);
    const x = [...document.querySelectorAll('#scale-chart line.minute')].map(l => +l.getAttribute('x1'));
    return [(at[0] - x[0]) / (x[1] - x[0]), y[0][0] + (at[1] - y[0][1]) / (y[1][1] - y[0][1]) * (y[1][0] - y[0][0])];
})"""


def test_the_heart_rate_and_the_baseline_are_drawn_on_the_grid(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    trace = record("1417")["trace"]
    for path, values, seconds in (("rate", trace["fhr"], 1), ("base", trace["baseline"], 10)):
        k = next(k for k, v in enumerate(values) if v is not None and k * seconds >= 1200)
        minute, bpm = tab.js(f"{POINTS}('{path}', {sum(v is not None for v in values[:k])})")
        assert minute == pytest.approx(k * seconds / 60, abs=0.01) and bpm == pytest.approx(values[k], abs=0.3)


def test_the_trace_marks_events_and_says_check_and_cannot_separate(site: Site, tab: Browser) -> None:
    long = next(i for i in shown_ids() if any(m.get("check") for m in record(i)["marks"]) and record(i)["trace"]["uc_not_separable"])
    _show(tab, site, long)
    drawn = tab.js("[...document.querySelectorAll('#scale-chart [data-kind]')].map(e => e.dataset.kind)")
    assert sorted(drawn) == sorted(m["kind"] for m in record(long)["marks"])
    words = tab.js("[...document.querySelectorAll('#scale-chart text')].map(e => e.textContent)")
    assert words.count("check") == sum(bool(m.get("check")) for m in record(long)["marks"])
    assert words.count("cannot separate contractions") == len(record(long)["trace"]["uc_not_separable"])
    tab.click("#trace-section .help summary")
    text = _text(tab, "#trace-section")
    assert "timing only, not strength" in text and "depend on your screen" in text


def test_the_overview_moves_the_standard_scale(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    tab.js("document.getElementById('overview').scrollIntoView({block: 'center'})")
    box = tab.js("(r => [r.x, r.y, r.width, r.height])(document.querySelector('#overview svg').getBoundingClientRect())")
    for kind in ("mousePressed", "mouseReleased"):
        tab.call("Input.dispatchMouseEvent", type=kind, x=box[0] + box[2] * 0.75, y=box[1] + 20, button="left", clickCount=1)
    middle = "(e => (e.scrollLeft + e.clientWidth / 2) / e.scrollWidth)(document.getElementById('scale-scroll'))"
    tab.wait(f"Math.abs({middle} - 0.75) < 0.03")
    tab.js("new Promise(done => requestAnimationFrame(() => setTimeout(done, 50)))")  # the frame follows the scroll event
    window = tab.js("(w => { const r = w.getBoundingClientRect(), s = document.querySelector('#overview svg').getBoundingClientRect(); return (r.x + r.width / 2 - s.x) / s.width })(document.querySelector('#overview .window'))")
    assert window == pytest.approx(0.75, abs=0.03)
    before = tab.js("document.getElementById('scale-scroll').scrollLeft")
    tab.js("document.querySelector('#overview [role=slider]').focus()")
    tab.key("ArrowLeft", 37)
    tab.wait(f"document.getElementById('scale-scroll').scrollLeft < {before}")
    assert "minutes" in tab.js("document.querySelector('#overview [role=slider]').getAttribute('aria-valuetext')")


def test_the_second_stage_is_a_closed_trace_without_readings(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    assert record("1488")["second_stage"] and tab.js("document.querySelector('#second details').open") is False
    tab.click("#second summary")
    tab.wait(f"{SEEN}('#second svg path.rate')")
    assert tab.js("document.querySelectorAll('#second [data-kind], #second path.base, #second table').length") == 0
    assert "trace only" in _text(tab, "#second").lower()
    without = next(i for i in shown_ids() if record(i)["second_stage"] is None)
    _go(tab, without)
    assert not tab.js(f"{SEEN}('#second')")


# ---- alerts


def _press(tab: Browser, k: int) -> None:
    """Click alert ``k`` of the record, and open the details first if it is there."""
    tab.js(f"(() => {{ const d = document.querySelector('#alerts [data-alert=\"{k}\"]').closest('details'); if (d) d.open = true }})()")
    tab.click(f'#alerts [data-alert="{k}"]')


def test_alerts_say_what_and_when_and_highlight_the_trace(site: Site, tab: Browser) -> None:
    _show(tab, site, "1198")
    alerts = record("1198")["alerts"]
    assert tab.js("document.querySelectorAll('#alerts button').length") == len(alerts) > 1
    long = next(k for k, a in enumerate(alerts) if a["kind"] == "fall_5")
    words = tab.js(f"document.querySelector('#alerts [data-alert=\"{long}\"]').innerText")
    assert words == "Fall of 6 min 9 s to 61 bpm, not recovered at the end"
    _press(tab, long)
    assert tab.js("window.highlighted.start") == alerts[long]["start"]
    assert tab.js("document.querySelectorAll('#scale-chart .chosen').length") >= 1
    assert tab.js("document.querySelectorAll('#overview .chosen').length") >= 1
    assert tab.js(
        "(() => { const f = document.getElementById('scale-scroll').getBoundingClientRect();"
        "return [...document.querySelectorAll('#scale-chart .chosen')].map(e => e.getBoundingClientRect()).some(r => r.left < f.right && r.right > f.left) })()"
    )
    assert tab.js(f"document.querySelector('#alerts [data-alert=\"{long}\"]').getAttribute('aria-pressed')") == "true"
    assert NO_ALERT not in _text(tab, "#alerts-section")


def test_each_kind_of_alert_highlights_exactly_its_part(site: Site, tab: Browser) -> None:
    first = {}
    for record_id in shown_ids():
        for k, alert in enumerate(record(record_id)["alerts"]):
            first.setdefault(alert["kind"], (record_id, k, alert))
    assert {"repeated", "close", "fall_near"} <= set(first)
    for record_id, k, alert in first.values():
        _show(tab, site, record_id)
        _press(tab, k)
        assert tab.js("[window.highlighted.start, window.highlighted.end]") == [alert["start"], alert["end"]]
        box = tab.js("(() => { const o = document.getElementById('overview').getBoundingClientRect(), r = document.querySelector('#overview .chosen').getBoundingClientRect(); return [(r.left - o.left) / o.width, (r.right - o.left) / o.width] })()")
        assert box == pytest.approx([alert["start"] / 3600, alert["end"] / 3600], abs=0.005)


def test_alerts_are_in_three_groups_and_missing_signal_is_no_alert(site: Site, tab: Browser) -> None:
    wanted = {
        "Look at first": lambda g: bool(g["first"]),
        "Heart rate and contractions": lambda g: bool(g["heart"]),
        "Just under a limit": lambda g: bool(g["limit"]),
        "Signal quality": lambda g: bool(g["signal"]),
    }
    only_signal = next(i for i in shown_ids() if (g := record(i)["alert_groups"])["signal"] and not g["first"] and not g["heart"] and not g["limit"])
    all_three = next(i for i in shown_ids() if all(record(i)["alert_groups"][name] for name in ("heart", "limit", "signal")))
    for record_id in (only_signal, all_three):
        _show(tab, site, record_id)
        heads = tab.js("[...document.querySelectorAll('#alerts h3')].map(e => e.textContent)")
        data = record(record_id)
        expected = [name for name, shown in wanted.items() if shown(data["alert_groups"]) or (name == "Signal quality" and (data["not_checked"] or data["falls_in_30"]))]
        assert heads == expected
        assert (NO_ALERT in _text(tab, "#alerts-section")) == (record_id == only_signal)


def test_details_have_a_visible_count(site: Site, tab: Browser) -> None:
    record_id, line = next((i, line) for i in shown_ids() for line in record(i)["alert_groups"]["heart"] if len(line["details"]) > 1)
    _show(tab, site, record_id)
    words = tab.js(f"document.querySelector('#alerts [data-alert=\"{line['main']}\"]').closest('li').querySelector('summary').innerText")
    assert words == f"{len(line['details'])} more details"


def test_alert_lines_are_short(site: Site, tab: Browser) -> None:
    lines = []
    for record_id in shown_ids()[:40]:
        _show(tab, site, record_id)
        lines += tab.js("[...document.querySelectorAll('#alerts button .what')].map(e => e.textContent)")
    lengths = [len(line.split(" ")) for line in lines if "short return" not in line]
    assert sum(n <= 13 for n in lengths) > len(lengths) / 2 and max(lengths) <= 18
    assert max(len(line.split(" ")) for line in lines) <= 26  # a fall with returns needs more words


def test_the_plain_count_of_falls_is_under_signal_quality(site: Site, tab: Browser) -> None:
    record_id = next(i for i in shown_ids() if len(record(i)["falls_in_30"]) == 2)
    _show(tab, site, record_id)
    text = _text(tab, "#falls-in-30")
    assert all(f"{part['falls']} fall" in text for part in record(record_id)["falls_in_30"])
    assert tab.js("document.getElementById('falls-in-30').closest('.group').querySelector('h3').textContent") == "Signal quality"


def test_site_rules_have_one_small_label_explained_once(site: Site, tab: Browser) -> None:
    for kind in ("close", "fall_near"):
        record_id, k = next((i, k) for i in shown_ids() for k, a in enumerate(record(i)["alerts"]) if a["kind"] == kind)
        _show(tab, site, record_id)
        assert tab.js(f"document.querySelector('#alerts [data-alert=\"{k}\"] .tag').textContent") == "site rule"
        assert _text(tab, "#alerts-section").count("not a FIGO rule") == 1
    record_id, k = next((i, k) for i in shown_ids() for k, a in enumerate(record(i)["alerts"]) if a["kind"] == "repeated")
    _show(tab, site, record_id)
    assert not tab.js(f"Boolean(document.querySelector('#alerts [data-alert=\"{k}\"] .tag'))")


def test_no_alert_has_a_warning_and_sinusoidal_is_always_named(site: Site, tab: Browser) -> None:
    quiet = next(row["record_id"] for row in index() if "none" in row["filters"])
    for record_id, empty in ((quiet, True), ("1198", False)):
        _show(tab, site, record_id)
        text = _text(tab, "#alerts-section")
        assert (NO_ALERT in text) == empty and "Sinusoidal patterns are not looked for" in text


def test_a_check_that_could_not_be_done_is_named(site: Site, tab: Browser) -> None:
    record_id = next(i for i in shown_ids() if [p["check"] for p in record(i)["not_checked"]] == ["variability", "contractions"])
    _show(tab, site, record_id)
    text = _text(tab, "#alerts .signal")
    assert "Contractions could not be judged" in text and "Variability could not be judged" in text


# ---- readings


ROWS = {
    "Baseline": "baseline", "Variability (estimate)": "variability", "Accelerations": "accelerations",
    "Decelerations": "decelerations", "Of these over 3 minutes": "prolonged", "Of these near missing signal": "near_gap",
    "Shallow falls (10 to 15 bpm)": "shallow", "Contractions": "contractions", "Missing signal": "missing",
}
LIMITS = {"baseline": (110, 160), "variability": (5, 25)}


def _whole(value: float, field: str) -> str:
    """A whole number that never hides on which side of a limit the value is."""
    low, high = LIMITS[field]
    whole = int(value + 0.5)
    return f"<{low}" if value < low <= whole else f">{high}" if value > high >= whole else str(whole)


def _expected(field: str, column: dict) -> str:
    value = column[field]
    if value is None:
        return column.get(f"{field}_note") or "cannot assess"
    if field not in LIMITS:
        return f"{value:g}" + ("%" if field == "missing" else "")
    text = _whole(value, field)
    if field == "baseline" and "baseline_low" in column:
        low, high = _whole(column["baseline_low"], field), _whole(column["baseline_high"], field)
        text = low if low == high else f"{low} to {high}"
    return f"{text} {column[f'{field}_range']}"


@pytest.mark.parametrize("record_id", ["1417", "1218", "1047", "1488", "1021", "1109"])
def test_the_readings_table_shows_the_saved_readings(site: Site, tab: Browser, record_id: str) -> None:
    _show(tab, site, record_id)
    data = record(record_id)
    rows = tab.js("[...document.querySelectorAll('#readings tbody tr')].map(r => [...r.children].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))")
    assert [row[0].removesuffix(" bpm") for row in rows] == [name for name in ROWS if data["hour"]["shallow"] or ROWS[name] != "shallow"]
    for row in rows:
        field = ROWS[row[0].removesuffix(" bpm")]
        assert row[1:] == [_expected(field, column) for column in [*data["columns"], data["hour"]]]


def test_a_cell_outside_the_range_differs_in_words_and_weight(site: Site, tab: Browser) -> None:
    _show(tab, site, "1072")
    seen = tab.js(
        "[...document.querySelectorAll('#readings [data-field=baseline]')].filter(b => b.querySelector('.value')).map(b => [b.innerText.includes('outside'), +getComputedStyle(b.querySelector('.value')).fontWeight, parseFloat(getComputedStyle(b).borderLeftWidth)])"
    )
    assert any(outside for outside, *_ in seen)
    assert all((weight >= 700 and edge >= 3) == outside for outside, weight, edge in seen)


def test_the_table_states_its_limits_in_words(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    text = _text(tab, "#readings-section")
    for part in ("half or more", "FIGO 2015", "Cannot separate contractions", "Not visible"):
        assert part in text
    hidden = ("10th to 90th percentile", "lower than the full height", "more than 50 minutes", "true return")
    assert not any(part in text for part in hidden)
    tab.click("#measured summary")
    assert all(part in _text(tab, "#readings-section") for part in hidden)


def test_clicking_a_reading_highlights_that_part_of_the_trace(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    data = record("1488")
    column = next(k for k, c in enumerate(data["columns"]) if c["decelerations"])
    button = f"#readings button[data-field='decelerations'][data-column='{column}']"
    tab.click(button)
    state = tab.js("window.highlighted")
    first = 600 * column
    assert (state["start"], state["end"]) == (first, first + 600)
    marks = [m for m in data["marks"] if m["kind"] == "fall" and first <= m["start"] < first + 600]
    assert state["marks"] == marks
    assert tab.js("document.querySelectorAll('#scale-chart .chosen').length") == 1 + len(marks)
    assert "decelerations" in _text(tab, "#highlight-note").lower()
    tab.click(button)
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


# ---- the research model and the outcome


def test_the_model_has_its_full_name_and_its_reasons_are_folded(site: Site, tab: Browser) -> None:
    _show(tab, site, "1417")
    assert "the research model (v7)" in _text(tab, "#v7-title")
    assert _text(tab, "#category").lower() == record("1417")["v7"]["category"]
    assert "older measurements" in _text(tab, "#model-section") and "can differ from the table" in _text(tab, "#model-section")
    assert _text(tab, "#model-how summary") == "How the model got there"
    assert not any(tab.js(f"{SEEN}('{part}')") for part in ("#reasons table", "#words p", "#guidelines .guideline"))
    tab.click("#model-how summary")
    assert all(tab.js(f"{SEEN}('{part}')") for part in ("#reasons table", "#words p", "#guidelines .guideline"))
    assert "statistical links, not clinical reasoning" in _text(tab, "#model-how")


def test_1382_is_explained_as_a_doubtful_answer(site: Site, tab: Browser) -> None:
    _show(tab, site, "1382")
    note = _text(tab, "#example-note")
    data = record("1382")
    falls = sum(m["kind"] == "fall" for m in data["marks"])
    assert "doubtful" in note and "the trace does not support" in note and f"{falls} decelerations" in note
    _go(tab, "1417")
    assert not tab.js(f"{SEEN}('#example-note')")


def test_a_recording_without_a_category_shows_no_model_part(site: Site, tab: Browser) -> None:
    _show(tab, site, "1004")
    assert "Readings only" in _text(tab, "main")
    assert tab.js("[...document.querySelectorAll('.v7')].every(e => e.hidden)")


def test_the_outcome_is_closed_until_it_is_asked_for(site: Site, tab: Browser) -> None:
    missing = next(i for i in shown_ids() if record(i)["outcome"]["base_deficit"] is None)
    for record_id in ("1488", missing):
        _show(tab, site, record_id)
        assert tab.js("document.getElementById('outcome').open") is False
        tab.click("#outcome summary")
        outcome = _text(tab, "#outcome")
        assert f"{record(record_id)['outcome']['cord_ph']:.2f}" in outcome and "often do not match" in outcome
        assert ("not recorded" in outcome) == (None in record(record_id)["outcome"].values())
    _go(tab, "1417")
    assert tab.js("document.getElementById('outcome').open") is False


# ---- read it yourself


HIDDEN = ("#alerts", "#readings", "#category", "#model-how", "#outcome", "#filter")
CATEGORIES = ("Normal", "Suspicious", "Pathological", "⚠")
DRAWN = "document.querySelectorAll('#trace-section [data-kind], #trace-section path.base, #trace-section .chosen').length"


def _answer(tab: Browser, category: str = "suspicious") -> None:
    tab.js("document.getElementById('my-baseline').value = '135'")
    tab.click("#ask input[name=variability][value=inside]")
    tab.click("#ask input[name=decelerations][value=shorter]")
    tab.click(f"#ask input[name=category][value='{category}']")
    tab.click("#ask button[type=submit]")


def test_reading_it_yourself_is_on_at_first_and_hides_every_finding(site: Site, tab: Browser) -> None:
    for record_id in ("1488", "1004"):
        _open(tab, site, record_id)
        assert tab.js("document.getElementById('self').checked") is True
        assert not any(tab.js(f"{SEEN}('{part}')") for part in HIDDEN)
        assert tab.js(DRAWN) == 0 and tab.js("document.querySelectorAll('#scale-chart path.rate').length") == 1
        assert not any(word in _text(tab, "#trace-section").lower() for word in ("found", "baseline", "deceleration"))
        listed = tab.js("document.querySelector('.side').innerText + document.getElementById('pick').innerText")
        assert not any(word in listed for word in CATEGORIES)
        assert tab.js(f"{SEEN}('#ask')") and tab.js(f"{SEEN}('#background-line')")


def test_the_answers_stand_beside_the_readings_of_the_code(site: Site, tab: Browser) -> None:
    _open(tab, site, "1488")
    _answer(tab)
    assert all(tab.js(f"{SEEN}('{part}')") for part in HIDDEN) and tab.js(DRAWN) > 0
    rows = tab.js("[...document.querySelectorAll('#compare tbody tr')].map(r => [...r.children].map(c => c.innerText.trim()))")
    assert [row[0] for row in rows] == ["Baseline", "Variability", "Decelerations", "Overall category"]
    hour = record("1488")["hour"]
    assert rows[0][1] == "135 bpm" and _whole(hour["baseline_low"], "baseline") in rows[0][2]
    assert rows[1][1] == "5 to 25 bpm" and rows[2][1] == "up to 3 min" and rows[2][2].startswith(f"{hour['decelerations']}, {hour['prolonged']} over 3 min")
    assert rows[3][1] == "Suspicious" and rows[3][2].startswith("Research model (v7): Pathological")
    assert tab.js("document.getElementById('outcome').open") is False
    tab.click("#show-outcome")
    assert tab.js("document.getElementById('outcome').open") is True


def test_without_a_category_there_is_no_empty_model_answer(site: Site, tab: Browser) -> None:
    _open(tab, site, "1004")
    _answer(tab, "normal")
    text = _text(tab, "#compare")
    assert "model" not in text.lower() and "Your overall category: Normal" in text
    assert tab.js("document.querySelectorAll('#compare tbody tr').length") == 3


def test_an_empty_form_asks_for_an_answer(site: Site, tab: Browser) -> None:
    _open(tab, site, "1488")
    tab.click("#ask button[type=submit]")
    assert not tab.js(f"{SEEN}('#readings')") and "at least one" in _text(tab, "#ask-message")


def test_the_next_recording_asks_again_and_the_mode_can_be_left(site: Site, tab: Browser) -> None:
    _open(tab, site, "1488")
    _answer(tab)
    _go(tab, "1004")
    assert not tab.js(f"{SEEN}('#compare')") and not tab.js(f"{SEEN}('#readings')")
    assert tab.js("[document.getElementById('my-baseline').value, document.querySelectorAll('#ask input:checked').length]") == ["", 0]
    tab.click("#skip-self")
    assert tab.js("document.getElementById('self').checked") is False and tab.js(f"{SEEN}('#readings')") and not tab.js(f"{SEEN}('#ask')")
    _go(tab, "1488")
    assert tab.js(f"{SEEN}('#category')")
    tab.click("#self")
    assert not tab.js(f"{SEEN}('#readings')") and tab.js(f"{SEEN}('#ask')")


def test_an_active_filter_does_not_show_while_an_answer_is_awaited(site: Site, tab: Browser) -> None:
    _show(tab, site, "1488")
    tab.js("(e => { e.value = 'prolonged'; e.dispatchEvent(new Event('change', {bubbles: true})) })(document.getElementById('filter'))")
    tab.click("#self")
    assert tab.js("document.querySelectorAll('#records a').length") == len(shown_ids())


def test_the_order_of_the_list_does_not_give_the_category_away(site: Site, tab: Browser) -> None:
    _open(tab, site, "1488")
    for part in ("#records ul:first-of-type a", "#pick optgroup:first-of-type option"):
        ids = tab.js(f"[...document.querySelectorAll('{part}')].map(e => +(e.value || e.hash.slice(1)))")
        assert len(ids) == 10 and ids == sorted(ids)


def test_an_answer_is_not_saved_or_sent(site: Site, tab: Browser) -> None:
    _open(tab, site, "1488")
    before = len(tab.requests())
    _answer(tab)
    assert tab.requests()[before:] == []
    assert tab.js("[localStorage.length, sessionStorage.length, document.cookie, location.search, location.hash]") == [0, 0, "", "", "#1488"]


def test_no_request_leaves_the_site(site: Site, tab: Browser, phone: Browser) -> None:
    for browser in (tab, phone):
        urls = [url for url in browser.requests() if not url.startswith(("data:", "about:"))]
        assert urls and all(url.startswith(site.url) for url in urls)


def test_no_page_error(tab: Browser, phone: Browser) -> None:
    assert tab.problems() == phone.problems() == []
