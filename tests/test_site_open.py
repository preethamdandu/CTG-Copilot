"""Opening an own recording in a real browser: the project's Python, no request, the same readings."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from ctg.config import load_config, repo_root
from tests.browser import CHROME, Browser, Site
from tests.site_files import WEB, index, record

RAW = repo_root() / load_config()["data"]["raw_dir"]
READY = "document.body?.dataset.ready === 'yes'"
STATE = "document.body.dataset.ready"
EXAMPLES = [row["record_id"] for row in index() if row["v7"]]
KEYS = ("columns", "hour", "marks", "alerts", "alert_groups", "falls_in_30", "not_checked", "trace", "ends", "second_stage")

needs_browser = pytest.mark.skipif(CHROME is None, reason="needs Chrome")
needs_recordings = pytest.mark.skipif(not (RAW / "1417.dat").is_file(), reason="needs the public recordings; run python scripts/download_data.py")


@pytest.fixture(scope="module")
def site() -> Iterator[Site]:
    with Site() as running:
        yield running


@pytest.fixture(scope="module")
def tab(site: Site) -> Iterator[Browser]:
    """One tab for the module, because the Python engine is loaded once per page."""
    with Browser() as browser:
        browser.open(f"{site.url}open.html", READY)
        yield browser


def _pair(record_id: str) -> list[Path]:
    return [RAW / f"{record_id}.hea", RAW / f"{record_id}.dat"]


@pytest.fixture(scope="module")
def csv_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An invented hour, with two falls that have 10 seconds between them."""

    def rate(second: float) -> float:
        return 100 if 1000 <= second < 1100 or 1110 <= second < 1210 else 140 + second % 9

    path = tmp_path_factory.mktemp("csv") / "invented.csv"
    rows = (f"{k / 4},{rate(k / 4)},{10 + 40 * (k // 240 % 3 == 0)}" for k in range(14400))
    path.write_text("time,heart rate,contractions\n" + "\n".join(rows))
    return path


def _choose(tab: Browser, paths: list[Path]) -> None:
    tab.js("document.body.dataset.ready = 'no'")
    tab.js("document.getElementById('file').dispatchEvent(new MouseEvent('click', {cancelable: true}))")  # as a visitor does
    tab.choose_files("#file", paths)
    tab.wait(READY, 90)


@needs_browser
def test_the_engine_is_loaded_only_when_a_file_is_chosen_and_only_from_this_site(site: Site, tab: Browser, csv_file: Path) -> None:
    assert not [url for url in tab.requests() if "pyodide" in url or url.endswith(".py")]
    assert not tab.js("document.getElementById('reading').checkVisibility()")
    _choose(tab, [csv_file])
    assert tab.js("document.getElementById('reading').checkVisibility()"), tab.js("document.getElementById('message').textContent")
    urls = [url for url in tab.requests() if not url.startswith(("data:", "about:"))]
    assert any(url.endswith("ctg/features.py") for url in urls) and any(url.endswith(".wasm") for url in urls)
    outside = [url for url in urls if not url.startswith((site.origin, f"blob:{site.origin}"))]
    assert outside == []


@needs_browser
def test_opening_a_file_makes_no_request_and_the_reader_cannot_make_one(tab: Browser, csv_file: Path) -> None:
    before = len(tab.requests())
    _choose(tab, [csv_file])
    tab.js("new Promise(done => setTimeout(done, 300))")
    assert tab.requests()[before:] == []
    (worker,) = tab.workers
    for name in ("fetch", "XMLHttpRequest", "WebSocket", "EventSource", "WebTransport", "Worker", "importScripts", "indexedDB", "caches"):
        assert tab.js(f"typeof self.{name}", worker) == "undefined", name
    assert tab.js("import('https://example.com/x.js').then(() => 'loaded', () => 'blocked')", worker) == "blocked"
    assert tab.js("[localStorage.length, sessionStorage.length, document.cookie, location.search + location.hash]") == [0, 0, "", ""]


@needs_browser
@needs_recordings
@pytest.mark.parametrize("record_id", EXAMPLES)
def test_the_ten_examples_give_exactly_the_readings_of_the_build(tab: Browser, record_id: str) -> None:
    _choose(tab, _pair(record_id))
    opened = json.loads(tab.js("JSON.stringify(shownData)"))
    saved = record(record_id)
    for key in KEYS:
        assert opened[key] == saved[key], key


@needs_browser
def test_an_opened_recording_joins_neighbouring_falls_and_gives_the_alert(tab: Browser, csv_file: Path) -> None:
    _choose(tab, [csv_file])
    assert tab.js("shownData.alerts.map(a => [a.kind, a.start, a.end])") == [["fall_3", 1000, 1210], ["variability_low_in_fall", 1000, 1210]]
    assert "Fall of 3 min 30 s to" in tab.js("document.getElementById('alerts').innerText")
    tab.click("#alerts button")
    assert tab.js("window.highlighted.start") == 1000


@needs_browser
def test_an_opened_recording_gets_the_new_alerts_in_the_same_words(tab: Browser, tmp_path: Path) -> None:
    path = tmp_path / "falls.csv"
    low = [(1000, 1120), (1200, 1320), (1400, 1520), (2000, 2170), (3500, 3600)]
    rows = (f"{k / 4},{140 - 40 * any(a <= k / 4 < b for a, b in low) + k % 9},{10 + 40 * (k // 240 % 3 == 0)}" for k in range(14400))
    path.write_text("time,heart rate,contractions\n" + "\n".join(rows))
    _choose(tab, [path])
    text = tab.js("document.getElementById('alerts-section').textContent")
    assert "just under 3 min" in text and "Check the trace" in text and "close falls" in text
    assert "not recovered at the end" in text and "not a FIGO rule" in text


@needs_browser
def test_an_opened_recording_can_be_replayed_without_a_request(tab: Browser, csv_file: Path) -> None:
    _choose(tab, [csv_file])
    before = len(tab.requests())
    assert not tab.js("document.getElementById('copy-link').checkVisibility()")
    tab.click("#replay-open")
    tab.wait("document.getElementById('replay-bar').dataset.minute === '1'")
    tab.js("(() => { const s = document.getElementById('replay-minute'); s.value = 30; s.dispatchEvent(new Event('input')) })()")
    tab.wait("document.getElementById('replay-bar').dataset.minute === '30'")
    assert tab.js("shownData.trace.fhr.slice(1800).every(v => v === null) && shownData.trace.fhr[1700] !== null")
    assert "Fall of 3 min 30 s" in tab.js("document.getElementById('alerts').innerText")
    tab.click("#replay-leave")
    assert tab.js("shownData.trace.fhr[3000] !== null") and tab.requests()[before:] == []


@needs_browser
def test_45_minutes_at_140_then_15_at_70_gives_a_clear_alert(tab: Browser, tmp_path: Path) -> None:
    path = tmp_path / "slow.csv"
    rows = (f"{k / 4},{(140 if k < 10800 else 70) + k % 9},{10 + 40 * (k // 240 % 3 == 0)}" for k in range(14400))
    path.write_text("time,heart rate,contractions\n" + "\n".join(rows))
    _choose(tab, [path])
    text = tab.js("document.getElementById('alerts-section').innerText")
    assert "Rate below 100 bpm for 15 min, −15 to 0 min" in text
    assert "does not mean the trace is normal" not in text
    assert "outside, low" in tab.js("document.querySelector(\"#readings button[data-field='baseline'][data-column='5']\").innerText")


@needs_browser
@needs_recordings
def test_an_opened_recording_has_no_category_and_says_why(tab: Browser) -> None:
    _choose(tab, _pair("1417"))
    text = tab.js("document.querySelector('main').innerText")
    assert "No category is shown" in text and "11 of 16" in text
    for word in ("Suspicious", "Pathological", "balanced accuracy"):
        assert word not in text
    assert "outcome" not in text.lower() and "Apgar" not in text
    assert "1417" not in text
    assert tab.js("document.querySelectorAll('#readings button').length") == 56
    assert tab.js("document.querySelectorAll('#scale-scroll svg').length") == 1


@needs_browser
def test_a_csv_is_read_and_a_wrong_file_is_refused_with_the_reason(tab: Browser, tmp_path: Path) -> None:
    before = len(tab.problems())
    rows = [f"{k / 4},{140 + k % 9},{10 + 40 * (k // 240 % 3 == 0)}" for k in range(14400)]
    good, wrong = tmp_path / "good.csv", tmp_path / "wrong.csv"
    good.write_text("time,heart rate,contractions\n" + "\n".join(rows))
    wrong.write_text("time,heart rate,contractions\n" + "\n".join(f"{k / 4},{2.3},{10}" for k in range(14400)))
    _choose(tab, [good])
    assert tab.js("shownData.ends") == "the recording"
    assert "end of the recording" in tab.js("document.querySelector('main').innerText")
    _choose(tab, [wrong])
    assert "beats per second" in tab.js("document.getElementById('message').innerText")
    assert not tab.js("document.getElementById('reading').checkVisibility()")
    assert tab.js("shownData") is None
    big = tmp_path / "big.csv"
    with big.open("wb") as handle:
        handle.truncate(21_000_000)
    _choose(tab, [big])
    assert "20 MB" in tab.js("document.getElementById('message').innerText")
    assert tab.problems()[before:] == []


def test_the_page_says_what_happens_to_the_file() -> None:
    page = re.sub(r"\s+", " ", (WEB / "open.html").read_text())
    assert "never leaves your browser" in page and "de-identified" in page
    assert page.index("de-identified") < page.index('type="file"')
    for part in ("at least 20 minutes", "more than half", "seconds", "bpm", ".hea", ".dat"):
        assert part in page


def test_both_pages_take_the_shared_parts_from_one_file() -> None:
    parts = (WEB / "parts.js").read_text()
    for part in ("trace-section", "alerts-section", "readings-section", "second"):
        assert parts.count(f'<section id="{part}"') == 1
        for name in ("index.html", "open.html"):
            assert f'<div data-part="{part}"></div>' in (WEB / name).read_text()


def test_the_engine_files_are_the_published_ones() -> None:
    import hashlib

    folder = WEB / "vendor" / "pyodide"
    lock = json.loads((folder / "pyodide-lock.json").read_text())
    for name in ("numpy", "pyyaml"):
        entry = lock["packages"][name]
        assert hashlib.sha256((folder / entry["file_name"]).read_bytes()).hexdigest() == entry["sha256"]
