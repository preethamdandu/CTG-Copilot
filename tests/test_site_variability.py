"""Low variability and shallow falls on the page, on invented hours. Rules: docs/display_rules.md, section 11."""

import json

import numpy as np

from tests.browser import CHROME, Browser, Site
from tests.test_display import read
from tests.test_measure import FS, dips, rate
from tests.test_site_browser import READY, _text, site, tab  # noqa: F401 - fixtures

import pytest

pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Google Chrome or Chromium")


def show(tab: Browser, site: Site, hour: dict) -> None:  # noqa: F811
    """Draw an invented hour on the page of the recordings."""
    tab.open(site.url + "index.html#1417", READY)
    data = {**hour, "ends": "the recording", "second_stage": None, "record_id": "1417", "v7": None}
    tab.js(f"(() => {{ byId('self').checked = false; draw({{ ...shownData, ...{json.dumps(data)} }}) }})()")


def test_shallow_falls_are_shown_and_never_called_decelerations(site: Site, tab: Browser) -> None:  # noqa: F811
    hour = read(dips(13))
    show(tab, site, hour)
    alerts = _text(tab, "#alerts")
    assert "Variability below 5 bpm for 60 min" in alerts and "with 19 shallow falls" in alerts
    assert tab.js("document.querySelector('#readings [data-field=shallow][data-column=\"6\"]').textContent") == "19"
    assert tab.js("document.querySelector('#readings [data-field=decelerations][data-column=\"6\"]').textContent") == "0"
    rows = tab.js("[...document.querySelectorAll('#falls tbody tr')].map(r => r.textContent)")
    assert len(rows) == 19 and all("shallow fall" in row for row in rows)
    assert tab.js("document.querySelectorAll('#scale-chart .shallow').length") == 19
    assert "shallow" in _text(tab, "#trace-note").lower()
    tab.click("#report-open")
    assert "Shallow falls" in _text(tab, "#sheet") and "19" in _text(tab, "#sheet")


def test_the_nice_limit_is_named(site: Site, tab: Browser) -> None:  # noqa: F811
    show(tab, site, read(np.r_[rate((40, 140), swing=1), rate((20, 140), swing=6)]))
    assert "Variability below 5 bpm for 40 min" in _text(tab, "#alerts") and "NICE NG229 amber limit" in _text(tab, "#alerts")
    tab.click("#report-open")
    assert "NICE NG229 amber limit" in _text(tab, "#sheet")


def test_low_in_every_column_is_a_site_rule(site: Site, tab: Browser) -> None:  # noqa: F811
    fhr = rate((60, 140), swing=1)
    fhr[1200 * FS :] = 0
    show(tab, site, read(fhr))
    text = " ".join(_text(tab, "#alerts").split())
    assert "Variability below 5 bpm in every 10-minute part that could be measured (2 of 6)" in text and "site rule" in text
