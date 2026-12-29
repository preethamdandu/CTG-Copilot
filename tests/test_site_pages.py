"""The text pages: the notice, the menu, the saved results, and limits that match the code."""

import json
import re
from html.parser import HTMLParser

import pytest

from ctg import features
from ctg.config import repo_root
from tests.site_files import WEB, index
from viewer import measure

PAGES = ("index.html", "open.html", "definitions.html", "results.html", "how.html", "practice.html", "study.html")
RESULT = json.loads((repo_root() / "evals" / "results" / "score_v7_half_b.json").read_text())


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _text(name: str) -> str:
    parser = _Text()
    parser.feed((WEB / name).read_text())
    return re.sub(r"\s+", " ", " ".join(parser.parts))


@pytest.mark.parametrize("name", PAGES)
def test_every_page_has_the_notice_the_menu_and_a_strict_policy(name: str) -> None:
    page = (WEB / name).read_text()
    assert "Research only, not for clinical use." in page[: page.index("<main")]
    menu = page[page.index('<nav class="site"') : page.index("</nav>")]
    for other in PAGES:
        assert f'href="{other}"' in menu
    assert menu.count('aria-current="page"') == 1 and f'href="{name}" aria-current="page"' in menu
    assert "default-src 'none'" in page and "form-action 'none'" in page
    assert page.count("<h1") == 1


@pytest.mark.parametrize("name", PAGES)
def test_a_page_loads_nothing_from_another_site(name: str) -> None:
    page = (WEB / name).read_text()
    assert not re.search(r"""(src|srcset|action)=["']?(https?:)?//|<link[^>]+href=["'](https?:)?//|@import|url\(""", page)


def test_the_definitions_name_the_three_guidelines_and_link_to_them() -> None:
    page, text = (WEB / "definitions.html").read_text(), _text("definitions.html")
    for name, link in (
        ("FIGO 2015", "https://doi.org/10.1016/j.ijgo.2015.06.020"),
        ("NICE NG229", "https://www.nice.org.uk/guidance/ng229/chapter/Recommendations"),
        ("ACOG 2025", "https://doi.org/10.1097/AOG.0000000000006049"),
    ):
        assert name in text and link in page
    assert "This site uses FIGO 2015" in text and "in our own words" in text
    assert "not verified" in text


def test_the_limits_of_this_site_are_those_in_the_code() -> None:
    text = _text("definitions.html")
    assert features.ACCEL_DECEL_BPM == 15 and "15 bpm or more below the baseline" in text
    assert features.MIN_EVENT_SECONDS == 15 and "15 seconds or longer" in text
    assert features.ABRUPT_SECONDS == 30 and "under 30 seconds after the start" in text
    assert features.NADIR_ALIGN_SECONDS == 15 and "within 15 seconds of the peak" in text
    assert measure.PROLONGED_SECONDS == 180 and "Longer than 3 minutes" in text
    assert measure.LEVEL_SECONDS == 600 and "holds for about 10 minutes" in text
    assert measure.MAX_JOIN_SECONDS == 60 and "under a minute apart" in text
    assert (measure.RETURN_SECONDS, measure.RETURN_BPM) == (15, 5) and "15 seconds within 5 bpm of the baseline" in text
    assert measure.MAX_CONTRACTION_SECONDS == 120 and "longer than 2 minutes is marked \"check\"" in text
    assert "possible prolonged" not in text.lower()


def test_figo_on_shallow_late_decelerations_is_given() -> None:
    text = _text("definitions.html")
    assert "With no accelerations and reduced variability, falls of 10 to 15 bpm count too (section 4.1.4)" in text
    assert "45 to 120 seconds" in text


def test_the_results_start_with_the_misses_and_equal_the_saved_scores() -> None:
    text = _text("results.html")
    counts, total = RESULT["v7"]["counts"], RESULT["n_eligible"]
    sick = counts["pathological"]
    missed = sick["n"] - sick["pathological"]
    alarms, others = RESULT["v7"]["false_alarms"]
    accuracy = RESULT["v7"]["all_eligible"]["model_only_balanced_accuracy"]
    low, high = RESULT["v7"]["all_eligible"]["model_only_balanced_accuracy_ci95"]
    human = RESULT["human"]
    first = f"missed {missed} of {sick['n']} pathological recordings"
    later = [
        f"called {sick['normal']} of them normal",
        f"{alarms} false alarms in {others}",
        f"{accuracy:.3f} ({low:.3f} to {high:.3f})",
        f"{human['expert_median_balanced_accuracy']:.3f}",
        f"{human['system_median_on_the_same_labels']['v7']:.3f}",
        f"{total} recordings",
        f"{RESULT['doubt']['marked'][0]} of {RESULT['doubt']['marked'][1]}",
        f"{RESULT['doubt']['not_marked'][0]} of {RESULT['doubt']['not_marked'][1]}",
        f"{sum(counts[c]['pathological'] for c in counts)} recordings pathological, {sick['pathological']} were",
    ]
    assert all(part in text for part in [first, *later]), [part for part in later if part not in text]
    assert text.index(first) < min(text.index(part) for part in later)
    cells = [int(v) for v in re.findall(r'<td class="count">(\d+)</td>', (WEB / "results.html").read_text())]
    names = ("normal", "suspicious", "pathological")
    assert cells == [counts[row][column] for row in names for column in names]


def test_how_it_works_says_which_recordings_are_used_and_which_are_left_out() -> None:
    text = _text("how.html")
    assert "1382 and 1165" in text and "docs/display_rules.md" in (WEB / "how.html").read_text()
    unmarked = [row["record_id"] for row in index() if not row["end_marked"]]
    assert all(record_id in text for record_id in unmarked)


@pytest.mark.parametrize("name", PAGES)
def test_the_model_is_introduced_by_its_full_name(name: str) -> None:
    text = _text(name)
    first = text.find("v7")
    assert first < 0 or text[:first].lower().endswith("the research model (")
