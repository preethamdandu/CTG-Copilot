"""The one-page report: one A4 page, true centimetres, everything on it, and made in the browser."""

import base64
import re
from pathlib import Path

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import record, shown_ids
from tests.test_site_browser import SEEN, _open, _show, _text, site, tab  # noqa: F401 - fixtures
from tests.test_site_open import READY, _choose, csv_file  # noqa: F401 - fixture

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
CM = 96 / 2.54


def _pages(tab: Browser, save: Path | None = None) -> int:
    pdf = base64.b64decode(tab.call("Page.printToPDF", preferCSSPageSize=True, printBackground=True)["data"])
    if save:
        save.write_bytes(pdf)
    assert re.search(rb"/MediaBox \[0 0 59[45](\.\d+)? 84[12]", pdf)  # A4, upright
    return len(re.findall(rb"/Type /Page\b", pdf))


def test_the_report_has_every_part_and_fits_one_page(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1198")
    tab.click("#report-open")
    assert tab.js(f"{SEEN}('#report')") and not tab.js(f"{SEEN}('#trace-section')") and not tab.js(f"{SEEN}('#records')")
    text = _text(tab, "#sheet")
    for part in ("Research only, not for clinical use", "Record 1198", "39 weeks", "Fall of 6 min 9 s to 61 bpm", "Baseline", "144 to 155", "Sinusoidal patterns are not looked for", "1 cm/min", "20 bpm/cm"):
        assert part in text, part
    assert _pages(tab) == 1
    tab.click("#report-close")
    assert tab.js(f"{SEEN}('#trace-section')") and not tab.js(f"{SEEN}('#report')")
    assert tab.js("document.activeElement.id") == "report-open"


def test_the_trace_on_paper_is_at_the_standard_scale(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    tab.js("document.querySelector('#speed input[value=\"3\"]').click()")
    tab.click("#report-open")
    lines = tab.js("[...document.querySelectorAll('#report-chart .minute')].map(e => e.getBoundingClientRect().x)")
    assert lines[1] - lines[0] == pytest.approx(CM, abs=0.05)
    twenty = tab.js("[120, 140].map(b => document.querySelector(`#report-chart [data-bpm='${b}']`).getBoundingClientRect().y)")
    assert twenty[0] - twenty[1] == pytest.approx(CM, abs=0.05)
    box = tab.js("(() => { const r = document.getElementById('report-trace').getBoundingClientRect(); return [r.x, r.width] })()")
    assert box[1] == pytest.approx(18 * CM, abs=1)
    tab.js("(() => { const s = document.getElementById('report-part'); s.value = '42'; s.dispatchEvent(new Event('change')) })()")
    assert tab.js("document.querySelectorAll('#report-chart .minute')[42].getBoundingClientRect().x") == pytest.approx(box[0], abs=1)


def test_no_recording_needs_a_second_page(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    heights = tab.js(
        "(async () => { const out = {}; for (const row of index) { const data = await recordData(row.record_id); draw(data); openReport();"
        " out[row.record_id] = (() => { const s = document.getElementById('sheet'); return s.clientHeight - 2 * parseFloat(getComputedStyle(s).paddingTop) })(); closeReport(); } return out })()"
    )
    assert len(heights) == len(shown_ids())
    assert {i: round(h / CM, 2) for i, h in heights.items() if h > 27.3 * CM} == {}
    fullest = max(heights, key=heights.get)
    _show(tab, site, fullest)
    tab.click("#report-open")
    assert _pages(tab) == 1


def test_the_report_is_not_offered_before_an_answer_or_in_a_replay(site: Site, tab: Browser) -> None:  # noqa: F811
    _open(tab, site, "1198")
    assert not tab.js(f"{SEEN}('#report-open')")
    tab.click("#self")
    assert tab.js(f"{SEEN}('#report-open')")
    tab.click("#replay-open")
    assert not tab.js(f"{SEEN}('#report-open')")


def test_the_report_of_an_opened_file_is_made_without_a_request(site: Site, tab: Browser, csv_file: Path) -> None:  # noqa: F811
    tab.open(site.url + "open.html", READY)
    _choose(tab, [csv_file])
    before = len(tab.requests())
    tab.click("#report-open")
    text = _text(tab, "#sheet")
    assert "Opened recording" in text and "invented" not in text and "Fall of 3 min 30 s" in text
    assert _pages(tab) == 1 and tab.requests()[before:] == []


def test_the_report_is_light_in_dark_mode(site: Site, tab: Browser) -> None:  # noqa: F811
    tab.scheme(True)
    _show(tab, site, "1198")
    tab.click("#report-open")
    assert tab.js("getComputedStyle(document.getElementById('sheet')).backgroundColor") == "rgb(255, 255, 255)"
    tab.scheme(False)


def test_the_report_repeats_the_saved_readings(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1488")
    tab.click("#report-open")
    row = tab.js("[...document.querySelectorAll('#sheet tbody tr')].find(r => r.cells[0].innerText.startsWith('Contractions')).innerText.split('\\t').slice(1)")
    data = record("1488")
    values = [column["contractions"] for column in (*data["columns"], data["hour"])]
    assert [int(v) if v.isdigit() else None for v in row] == values


def test_the_report_opens_on_the_part_with_the_first_alert_and_can_be_changed(site: Site, tab: Browser) -> None:  # noqa: F811
    _show(tab, site, "1417")
    parts = {0: 18, 14: 32, 28: 46, 42: 60}
    opened = tab.js(
        "(async () => { const out = {}; for (const row of index) { const data = await recordData(row.record_id); draw(data); byId('scale-scroll').scrollLeft = 0; openReport();"
        " out[row.record_id] = Number(byId('report-part').value); closeReport(); } return out })()"
    )
    used = set()
    for record_id, start in opened.items():
        data = record(record_id)
        lines = data["alert_groups"]["first"] + data["alert_groups"]["heart"] + data["alert_groups"]["limit"]
        if not lines:
            continue
        alert = data["alerts"][lines[0]["main"]]
        shared = {a: min(alert["end"], 60 * b) - max(alert["start"], 60 * a) for a, b in parts.items()}
        assert shared[start] == max(shared.values()) > 0, record_id
        used.add(start)
    assert used == set(parts)
    _show(tab, site, "1198")
    tab.click("#report-open")
    assert "first alert" in _text(tab, ".report-bar")
    tab.js("(() => { const s = document.getElementById('report-part'); s.value = '0'; s.dispatchEvent(new Event('change')) })()")
    assert "Below: −60 to −42 min" in _text(tab, "#sheet")
