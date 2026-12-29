"""When nothing is found, the box names what could not be checked. Rules: docs/display_rules.md, section 12."""

import re

import pytest

from tests.browser import CHROME, Browser, Site
from tests.site_files import record, shown_ids
from tests.test_display import read
from tests.test_measure import FS, bells, rate
from tests.test_site_browser import _show, _text, site, tab  # noqa: F401 - fixtures
from tests.test_site_variability import show

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")
ALL = "None of these checks was met. This does not mean the trace is normal."
SOME = "None met in the parts that could be checked."
EVERY_4 = range(60, 3500, 240)


def test_a_complete_hour_says_that_no_check_was_met(site: Site, tab: Browser) -> None:  # noqa: F811
    show(tab, site, read(rate((60, 140), swing=6), bells(EVERY_4)))
    assert _text(tab, "#no-alerts") == ALL


def test_parts_that_could_not_be_checked_are_named_in_the_box(site: Site, tab: Browser) -> None:  # noqa: F811
    fhr, uc = rate((60, 140), swing=6), bells(EVERY_4)
    fhr[600 * FS : 1080 * FS] = 0
    uc[2400 * FS : 3600 * FS] = 0
    show(tab, site, read(fhr, uc))
    for place in ("#no-alerts", "#sheet"):
        text = " ".join(_text(tab, place).split())
        assert SOME in text and "This does not mean the trace is normal." in text and ALL not in text
        for part in ("heart rate −50 to −40 min", "variability −50 to −40 min", "contractions and repeated falls −20 to 0 min", "8 minutes without heart rate"):
            assert part in text, part
        tab.click("#report-open")


def test_a_short_gap_is_named_too(site: Site, tab: Browser) -> None:  # noqa: F811
    fhr = rate((60, 140), swing=6)
    fhr[600 * FS : 780 * FS] = 0
    show(tab, site, read(fhr, bells(EVERY_4)))
    assert SOME in _text(tab, "#no-alerts") and "3 minutes without heart rate" in _text(tab, "#no-alerts")


def test_every_saved_recording_without_an_alert_says_the_truth(site: Site, tab: Browser) -> None:  # noqa: F811
    empty = [i for i in shown_ids() if not any(record(i)["alert_groups"][name] for name in ("first", "heart", "limit"))]
    _show(tab, site, empty[0])
    boxes = tab.js(f"(async () => {{ const out = {{}}; for (const id of {empty}) {{ draw(await recordData(id)); out[id] = byId('no-alerts').textContent }} return out }})()")
    assert set(boxes) == set(empty)
    for record_id, text in boxes.items():
        data = record(record_id)
        unseen = data["not_checked"] or data["hour"]["missing"] * 0.6 >= 1 or any(c["baseline_note"] for c in data["columns"])
        assert text.startswith(SOME if unseen else ALL[:30]), record_id
        assert bool(re.search("contractions", text)) == any(row["check"] == "contractions" for row in data["not_checked"])
