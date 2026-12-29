"""The replay, the cursor, the caliper and the link to a moment, in a real Chrome."""

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import record
from tests.test_site_browser import READY, SEEN, _open, _show, _text, phone, site, tab  # noqa: F401 - fixtures

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")


def _key(tab: Browser, name: str, times: int = 1, shift: bool = False) -> None:
    codes = {"ArrowLeft": 37, "ArrowRight": 39, "Home": 36, "End": 35, "PageUp": 33, "PageDown": 34, "Enter": 13, "Escape": 27}
    for _ in range(times):
        for kind in ("keyDown", "keyUp"):
            tab.call("Input.dispatchKeyEvent", type=kind, key=name, code=name, windowsVirtualKeyCode=codes[name], modifiers=8 if shift else 0, **({"text": "\r"} if name == "Enter" and kind == "keyDown" else {}))


def _replay_to(tab: Browser, minute: int) -> None:
    tab.js(f"(() => {{ const s = document.getElementById('replay-minute'); s.value = {minute}; s.dispatchEvent(new Event('input', {{bubbles: true}})) }})()")
    tab.wait(f"document.getElementById('replay-bar').dataset.minute === '{minute}'")


# ---- replay


def test_the_replay_shows_only_what_has_been_seen(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    assert not [url for url in tab.requests() if "/replay/" in url]
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    _replay_to(tab, 57)
    data = record("1198")
    assert tab.js("shownData.trace.fhr.length") == 3600 and tab.js("shownData.trace.fhr.slice(57 * 60).every(v => v === null)")
    assert data["trace"]["fhr"][57 * 60 + 5] is not None
    assert tab.js("shownData.marks.every(m => m.end <= 57 * 60)")
    assert "Happening now" in _text(tab, "#alerts")
    assert _text(tab, "#readings button[data-field=baseline][data-column='5']") == "not yet"
    for part in ("#model-section", "#outcome", "#second"):
        assert not tab.js(f"{SEEN}('{part}')")
    _replay_to(tab, 2)
    assert "Fall of 5 min" not in _text(tab, "#alerts-section")
    tab.click("#replay-leave")
    assert "Fall of 6 min 9 s to 61 bpm, not recovered at the end" in _text(tab, "#alerts") and tab.js(f"{SEEN}('#outcome')")


def test_the_replay_plays_pauses_changes_speed_and_stops_at_the_end(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    tab.js("document.getElementById('replay-speed').value = '4'; document.getElementById('replay-speed').dispatchEvent(new Event('change'))")
    minute = "Number(document.getElementById('replay-bar').dataset.minute)"
    start = tab.js(minute)
    assert _text(tab, "#replay-play") == "Pause"  # it starts at once
    tab.wait(f"{minute} >= {start + 2}")
    tab.click("#replay-play")
    paused = tab.js(minute)
    tab.js("new Promise(done => setTimeout(done, 700))")
    assert tab.js(minute) == paused and _text(tab, "#replay-play") == "Play"
    _replay_to(tab, 59)
    tab.click("#replay-play")
    tab.wait(f"{minute} === 60 && document.getElementById('replay-play').innerText === 'Play'")
    kept = "Object.fromEntries(Object.entries(shownData).filter(([k]) => ['marks', 'alerts', 'columns', 'hour'].includes(k)))"
    assert tab.js(kept) == {key: record("1417")[key] for key in ("marks", "alerts", "columns", "hour")}


def test_the_replay_hides_the_findings_while_an_answer_is_awaited(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site, "1198")
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    _replay_to(tab, 60)
    assert not tab.js(f"{SEEN}('#alerts')") and not tab.js("Boolean(document.querySelector('#scale-chart .deceleration, #scale-chart .base'))")
    tab.click("#replay-leave")
    assert tab.js(f"{SEEN}('#ask')")


def test_another_recording_ends_the_replay(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    tab.js("location.hash = '#1417'")
    tab.wait("document.getElementById('record-name').textContent === 'Record 1417' && document.body.dataset.ready === 'yes'")
    assert not tab.js(f"{SEEN}('#replay-bar')")
    tab.js("new Promise(done => setTimeout(done, 1200))")
    assert tab.js("shownData.record_id") == "1417" and tab.js("shownData.trace.fhr.at(-5)") == record("1417")["trace"]["fhr"][-5]


# ---- cursor and caliper


def test_the_cursor_gives_time_rate_and_distance_from_the_baseline(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.js("setCursor(3500)")
    rate, base = record("1198")["trace"]["fhr"][3500], record("1198")["trace"]["baseline"][350]
    assert _text(tab, "#readout") == f"−1:40 · {rate + 0.5:.0f} bpm · {base - rate:.0f} below baseline · fall 1".replace(f"{rate + 0.5:.0f}", str(int(rate + 0.5)))
    assert tab.js("document.querySelectorAll('#scale-chart .cursor').length") == 1
    x, y = tab.js("(() => { const r = document.getElementById('scale-scroll').getBoundingClientRect(); return [r.x + 100, r.y + 80] })()")
    tab.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    minute = tab.js("speed() * CM")
    expected = (tab.js("document.getElementById('scale-scroll').scrollLeft") + 100) / minute * 60
    assert tab.js("cursorAt()") == pytest.approx(expected, abs=2)


def test_the_cursor_does_not_give_the_baseline_away(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site, "1198")
    tab.js("setCursor(3500)")
    assert "bpm" in _text(tab, "#readout") and "baseline" not in _text(tab, "#readout")


def test_missing_signal_is_named_by_the_cursor(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.js("setCursor(1500)")
    assert _text(tab, "#readout") == "−35:00 · no signal"


def test_the_caliper_gives_length_and_depth(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.click("#caliper")
    tab.js("setCursor(3200); setPoint(); setCursor(3500); setPoint()")
    fhr = record("1198")["trace"]["fhr"]
    low = min(v for v in fhr[3200:3501] if v is not None)
    first, lowest = int(fhr[3200] + 0.5), int(low + 0.5)
    text = _text(tab, "#caliper-note")
    assert text.startswith("5 min long · ") and f"{first - lowest} bpm deep, from {first} to {lowest}" in text
    assert tab.js("document.querySelectorAll('#scale-chart .caliper').length") == 1


def test_cursor_and_caliper_work_with_the_keyboard(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    tab.js("document.getElementById('scale-scroll').focus()")
    _key(tab, "Home")
    assert tab.js("cursorAt()") == 0
    _key(tab, "PageDown", 2)
    _key(tab, "ArrowRight", 2)
    _key(tab, "ArrowLeft", 1, shift=True)
    assert tab.js("cursorAt()") == 129
    slider = tab.js("(() => { const e = document.getElementById('scale-scroll'); return [e.getAttribute('role'), e.getAttribute('aria-valuenow'), e.getAttribute('aria-valuetext')] })()")
    assert slider[0] == "slider" and slider[1] == "129" and "bpm" in slider[2]
    _key(tab, "Enter")
    _key(tab, "PageDown")
    _key(tab, "Enter")
    assert _text(tab, "#caliper-note").startswith("1 min long")
    _key(tab, "Escape")
    assert _text(tab, "#caliper-note") == ""
    _key(tab, "End")
    scroll = tab.js("(() => { const e = document.getElementById('scale-scroll'); return e.scrollLeft + e.clientWidth - e.scrollWidth })()")
    assert scroll == pytest.approx(0, abs=2)


def test_a_link_opens_the_same_recording_at_the_same_moment(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site, "1198@2700")
    assert _text(tab, "#record-name") == "Record 1198" and tab.js("cursorAt()") == 2700
    middle = tab.js("(() => { const e = document.getElementById('scale-scroll'); return (e.scrollLeft + e.clientWidth / 2) / e.scrollWidth })()")
    assert middle == pytest.approx(0.75, abs=0.02)
    tab.js("setCursor(2750)")
    tab.js("window.copied = ''; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => { window.copied = t; } } })")
    tab.click("#copy-link")
    tab.wait("window.copied")
    assert tab.js("window.copied") == f"{site.url}index.html#1198@2750"
    assert "copied" in _text(tab, "#link-note").lower() and _text(tab, "#record-name") == "Record 1198"


def test_a_wrong_link_opens_the_first_recording(site: Site, tab: Browser) -> None:  # noqa: F811
    for wrong in ("9999", "1198@99999", "abc@5"):
        _open(tab, site, wrong)
        assert _text(tab, "#record-name") == ("Record 1198" if wrong.startswith("1198") else "Record 1417")
        assert tab.js("cursorAt()") in (None, 3599)
    assert tab.problems() == []


def test_the_tools_do_not_push_the_trace_down_on_a_phone(site: Site, phone: Browser) -> None:  # noqa: F811
    _open(phone, site, "1198")
    top = "(s => document.querySelector(s).getBoundingClientRect().top + scrollY)"
    assert phone.js(f"{top}('#scale-scroll')") < phone.js(f"{top}('#caliper')") and phone.js(f"{top}('#scale-scroll')") < 1.5 * 844


def test_a_fall_that_is_going_on_comes_first_in_the_replay(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute")
    found = 0
    for minute in (55, 56, 57, 58, 59):
        _replay_to(tab, minute)
        now = tab.js("shownData.alert_groups.now.map(k => shownData.alerts[k])[0] || null")
        heads = tab.js("[...document.querySelectorAll('#alerts h3')].map(e => e.textContent)")
        assert ("Happening now" in heads) == bool(now)
        if now:
            found += 1
            assert heads[0] == "Happening now"
            minutes, rest = divmod(now["seconds"], 60)
            words = " ".join([f"{minutes} min"] * bool(minutes) + [f"{rest} s"] * bool(rest))
            first = _text(tab, "#alerts .now")
            assert f"{now['now']} bpm, low for {words}" in first and "not recovered yet" not in first
            assert "Just under a limit" not in heads or words not in _text(tab, "#alerts .group:last-of-type")
    assert found
